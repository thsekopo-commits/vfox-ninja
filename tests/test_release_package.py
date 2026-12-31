"""Offline release-gate regressions with synthetic fixtures, never published."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import native_arm64 as gate


class ReleasePackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="vfox-release-fixture-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.test_dir = self.source / "tests"
        self.test_dir.mkdir()
        shutil.copyfile(Path(gate.__file__), self.test_dir / "native_arm64.py")
        self.package = self.root / "package"
        self.package.mkdir()

    def fixture(self, version):
        for folder in ("hooks", "lib"):
            (self.source / folder).mkdir(exist_ok=True)
        (self.source / "metadata.lua").write_text(
            f'PLUGIN = {{}}\nPLUGIN.version = "{version}"\n', encoding="utf-8"
        )
        (self.source / "LICENSE").write_bytes(b"Synthetic source fixture.\n")
        (self.source / "hooks" / "available.lua").write_bytes(b"return {}\n")
        (self.source / "lib" / "util.lua").write_bytes(b"return {}\n")
        archive = self.package / f"vfox-ninja-{version}.zip"
        with zipfile.ZipFile(archive, "w") as output:
            for name in ("metadata.lua", "LICENSE", "hooks/available.lua", "lib/util.lua"):
                output.write(self.source / name, name)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        # Construct independently of the checker, to catch version- and URL-specific regressions.
        home = "https://github.com/thsekopo-commits/vfox-ninja"
        manifest = {
            "name": "ninja", "version": version,
            "homepage": home, "license": "Apache 2.0",
            "description": "Ninja plugin for the vfox version manager",
            "minRuntimeVersion": "0.3.0", "notes": [], "legacyFilenames": [],
            "manifestUrl": home + "/releases/download/manifest/manifest.json",
            "downloadUrl": home + f"/releases/download/v{version}/vfox-ninja-{version}.zip",
            "sha256": digest,
        }
        self.write_manifest(manifest)
        return archive, digest, manifest

    def write_manifest(self, manifest):
        (self.package / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, self.test_dir / "native_arm64.py", *args],
            check=False, capture_output=True, text=True, timeout=10,
        )

    def test_metadata_version_and_exact_package_for_two_versions(self):
        for version in ("0.1.1", "0.1.2", "12.34.56"):
            with self.subTest(version=version):
                archive, digest, _ = self.fixture(version)
                self.assertEqual(gate.checked_release_package(self.package, digest, self.source), archive)
                name = self.cli("--archive-name")
                self.assertEqual(name.returncode, 0, name.stderr)
                self.assertEqual(name.stdout.strip(), archive.name)
                check = self.cli("--check-release-package", str(self.package), digest)
                self.assertEqual(check.returncode, 0, check.stderr)
                self.assertIn(digest, check.stdout)

    def test_previous_version_cannot_satisfy_new_source(self):
        _, digest, old = self.fixture("0.1.1")
        self.fixture("0.1.2")
        self.write_manifest(old)
        with self.assertRaisesRegex(RuntimeError, "digest mismatch"):
            gate.checked_release_package(self.package, digest, self.source)

    def test_reject_wrong_version_url_and_manifest_url(self):
        _, digest, manifest = self.fixture("0.1.2")
        for key, wrong in [
            ("version", "0.1.1"),
            ("downloadUrl", manifest["downloadUrl"].replace("0.1.2", "0.1.1")),
            ("manifestUrl", "https://example.invalid/manifest.json"),
        ]:
            with self.subTest(key=key):
                self.write_manifest(dict(manifest, **{key: wrong}))
                with self.assertRaisesRegex(RuntimeError, "Unexpected release manifest"):
                    gate.checked_release_package(self.package, digest, self.source)

    def test_digest_mismatch_and_invalid_digest(self):
        archive, digest, _ = self.fixture("0.1.2")
        with self.assertRaisesRegex(RuntimeError, "Invalid packaging job digest"):
            gate.checked_release_package(self.package, "bad", self.source)
        archive.write_bytes(archive.read_bytes() + b"tamper")
        with self.assertRaisesRegex(RuntimeError, "digest mismatch"):
            gate.checked_release_package(self.package, digest, self.source)

    def test_valid_digest_cannot_hide_source_mismatch(self):
        _, digest, _ = self.fixture("0.1.2")
        (self.source / "lib" / "util.lua").write_bytes(b"return {changed=true}\n")
        with self.assertRaisesRegex(RuntimeError, "Package source mismatch"):
            gate.checked_release_package(self.package, digest, self.source)

    def test_extra_member_even_with_recomputed_digest(self):
        archive, _, manifest = self.fixture("0.1.2")
        with zipfile.ZipFile(archive, "a") as output:
            output.writestr("not-runtime.txt", "synthetic extra")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.write_manifest(dict(manifest, sha256=digest))
        with self.assertRaisesRegex(RuntimeError, "unexpected or duplicate members"):
            gate.checked_release_package(self.package, digest, self.source)

    def test_metadata_must_be_one_safe_literal(self):
        for content in ('PLUGIN = {}\n', 'PLUGIN.version = "0.1.2/evil"\n',
                        'PLUGIN.version = "0.1.2" .. suffix\n',
                        'PLUGIN.version = "0.1.2\'\n',
                        'PLUGIN.version = "0.1.1"\nPLUGIN.version = "0.1.2"\n'):
            with self.subTest(content=content):
                (self.source / "metadata.lua").write_text(content, encoding="utf-8")
                with self.assertRaises(RuntimeError):
                    gate.archive_name(self.source)
                self.assertNotEqual(self.cli("--archive-name").returncode, 0)


if __name__ == "__main__":
    unittest.main()
