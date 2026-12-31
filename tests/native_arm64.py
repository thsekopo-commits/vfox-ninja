"""Native vfox/Ninja installation gate (official pinned ARM64 archives only)."""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.request import Request, urlopen
import zipfile

VFOX = "1.1.1"
NINJA = "1.13.2"
BASE = "https://github.com/"
ASSETS = {
    "Linux": (
        "vfox_1.1.1_linux_aarch64.tar.gz",
        "5f05788b38bb8c72ee4d7ddbdb31fc0445d058b7768a1279521115c59e17dc71",
        "ninja-linux-aarch64.zip",
        "fd2cacc8050a7f12a16a2e48f9e06fca5c14fc4c2bee2babb67b58be17a607fc",
    ),
    "Windows": (
        "vfox_1.1.1_windows_aarch64.zip",
        "0704483f541ca8576320f9cd7d771007c9dff33c0e815b9aa5ad6b9f8e65cb8a",
        "ninja-winarm64.zip",
        "e52f0bdef9dfb1003229dbd6508a508c4073fd017247002adc66e5e806cb0391",
    ),
}
SOURCE = Path(__file__).resolve().parent.parent
MAX_DOWNLOAD = 128 * 1024 * 1024
MAX_BINARY = 96 * 1024 * 1024
PLUGIN_REPOSITORY = "thsekopo-commits/vfox-ninja"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fetch(url):
    req = Request(url, headers={"User-Agent": "vfox-ninja-native-test", "Cache-Control": "no-cache"})
    with urlopen(req, timeout=120) as response:
        data = response.read(MAX_DOWNLOAD + 1)
        require(len(data) <= MAX_DOWNLOAD, "Unexpectedly large response")
        return data


def official_archive(repo, version, name, digest):
    data = fetch(f"{BASE}{repo}/releases/download/v{version}/{name}")
    require(sha(data) == digest, f"SHA-256 mismatch for {name}")
    print(f"Verified {name}: {digest}", flush=True)
    return data


def safe_name(name):
    path = PurePosixPath(name)
    require(not path.is_absolute() and ".." not in path.parts and
            "\\" not in name and ":" not in name and "\0" not in name,
            f"Unsafe archive member: {name!r}")
    return path.name


def binary_from_archive(data, archive_name, basename):
    # Read only the selected regular member; never extract archive-controlled paths.
    matches = []
    if archive_name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for member in z.infolist():
                name = safe_name(member.filename)
                mode = stat.S_IFMT(member.external_attr >> 16)
                require(mode in (0, stat.S_IFREG, stat.S_IFDIR),
                        f"Non-regular zip entry: {member.filename}")
                if not member.is_dir() and name == basename:
                    require(member.file_size <= MAX_BINARY, "Oversized binary member")
                    matches.append(z.read(member))
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            for member in t.getmembers():
                name = safe_name(member.name)
                require(member.isfile() or member.isdir(), f"Non-regular tar entry: {member.name}")
                if member.isfile() and name == basename:
                    require(member.size <= MAX_BINARY, "Oversized binary member")
                    with t.extractfile(member) as f:
                        matches.append(f.read())
    require(len(matches) == 1, f"Expected exactly one regular {basename} in {archive_name}")
    return matches[0]


def check_binary(data, system):
    if system == "Linux":
        require(len(data) >= 20 and data[:6] == b"\x7fELF\x02\x01" and
                struct.unpack_from("<H", data, 18)[0] == 183, "Not native ELF AArch64")
    else:
        require(len(data) >= 64 and data[:2] == b"MZ", "Not a Windows executable")
        pe = struct.unpack_from("<I", data, 60)[0]
        require(pe + 6 <= len(data) and data[pe:pe+4] == b"PE\0\0" and
                struct.unpack_from("<H", data, pe+4)[0] == 0xAA64, "Not native PE ARM64")


def run(args, *, env=None, cwd=None):
    args = [str(a) for a in args]
    print("+", subprocess.list2cmdline(args), flush=True)
    result = subprocess.run(args, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", timeout=300)
    print(result.stdout, end="", flush=True)
    result.check_returncode()
    return result.stdout


def check_runner(system):
    require(os.environ.get("RUNNER_ARCH") == "ARM64", "Runner is not GitHub ARM64")
    if system == "Linux":
        arch = platform.machine().lower()
        require(arch in ("aarch64", "arm64"), f"Unexpected native OS architecture: {arch}")
    else:
        arch = run(["pwsh", "-NoProfile", "-NonInteractive", "-Command",
                    "([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture).ToString()"]).strip()
        require(arch.lower() == "arm64", f"Unexpected native OS architecture: {arch}")
    print(f"OS={system} arch={arch} runner={os.environ.get('RUNNER_ARCH')} "
          f"image={os.environ.get('ImageOS')} {os.environ.get('ImageVersion')} "
          f"commit={os.environ.get('GITHUB_SHA')}", flush=True)


def wait_for_rate_limit():
    # Plugin's public release API requests are anonymous. No token or credential is used.
    deadline = time.monotonic() + 720
    while True:
        core = json.loads(fetch("https://api.github.com/rate_limit"))["resources"]["core"]
        print(f"Anonymous GitHub API remaining={core['remaining']} reset={core['reset']}", flush=True)
        if core["remaining"] >= 8:
            return
        remaining = deadline - time.monotonic()
        require(remaining > 0, "Infrastructure blocker: anonymous GitHub API rate limit")
        delay = max(1, min(60, core["reset"] - time.time() + 2, remaining))
        time.sleep(delay)


def package_plugin(destination):
    files = [SOURCE / name for name in ("metadata.lua", "Injection.lua", "LICENSE", "README.md")]
    for folder in ("hooks", "lib"):
        files.extend(sorted(p for p in (SOURCE / folder).rglob("*.lua") if p.is_file()))
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for path in files:
            require(path.is_file() and not path.is_symlink() and
                    path.resolve().is_relative_to(SOURCE), f"Unexpected plugin file: {path}")
            z.write(path, path.relative_to(SOURCE).as_posix())
    # vfox 1.1.1 has a separate plugin ZIP checksum-verification gap (#1113).
    # Check generated local ZIP members against the checked-out trusted source.
    with zipfile.ZipFile(destination) as z:
        require(set(z.namelist()) == {p.relative_to(SOURCE).as_posix() for p in files}, "Unexpected local plugin archive content")
        for path in files:
            require(z.read(path.relative_to(SOURCE).as_posix()) == path.read_bytes(), "Local plugin archive differs from source")
    digest = sha(destination.read_bytes())
    print(f"Verified local plugin archive: {digest}", flush=True)
    return digest


def plugin_version(source=SOURCE):
    # Parse the maintained literal assignment without executing Lua from a PR.
    metadata = (source / "metadata.lua").read_text(encoding="utf-8")
    assignments = re.findall(r"^\s*PLUGIN\.version\s*=\s*(.*?)\s*$", metadata, re.MULTILINE)
    require(len(assignments) == 1, "Expected one PLUGIN.version assignment")
    version = re.fullmatch(r'["\']([0-9]+\.[0-9]+\.[0-9]+)["\']', assignments[0])
    require(version and assignments[0][0] == assignments[0][-1],
            "PLUGIN.version must be a literal MAJOR.MINOR.PATCH")
    return version.group(1)


def archive_name(source=SOURCE):
    return f"vfox-ninja-{plugin_version(source)}.zip"


def checked_release_package(directory, expected, source=SOURCE):
    """Validate the official tool's exact artifact and every runtime source byte."""
    directory = Path(directory).resolve(strict=True)
    version = plugin_version(source)
    archive = directory / archive_name(source)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    require(re.fullmatch(r"[0-9a-f]{64}", expected), "Invalid packaging job digest")
    require(sha(archive.read_bytes()) == expected == manifest["sha256"], "Package digest mismatch")
    expected_manifest = {
        "name": "ninja", "version": version,
        "homepage": BASE + PLUGIN_REPOSITORY,
        "license": "Apache 2.0", "description": "Ninja plugin for the vfox version manager",
        "minRuntimeVersion": "0.3.0", "notes": [], "legacyFilenames": [],
        "manifestUrl": f"{BASE}{PLUGIN_REPOSITORY}/releases/download/manifest/manifest.json",
        "downloadUrl": f"{BASE}{PLUGIN_REPOSITORY}/releases/download/v{version}/{archive.name}",
        "sha256": expected,
    }
    require(manifest == expected_manifest, "Unexpected release manifest metadata")
    files = [source / name for name in ("metadata.lua", "LICENSE")]
    for folder in ("hooks", "lib", "bin"):
        files.extend(sorted(p for p in (source / folder).rglob("*") if p.is_file()))
    paths = {p.relative_to(source).as_posix(): p for p in files}
    with zipfile.ZipFile(archive) as z:
        require(len(z.namelist()) == len(paths) and set(z.namelist()) == set(paths),
                "Official package contains unexpected or duplicate members")
        for name, path in paths.items():
            require(not path.is_symlink() and path.resolve().is_relative_to(source),
                    "Unexpected runtime source path")
            require(z.read(name) == path.read_bytes(), f"Package source mismatch: {name}")
    print(f"Verified exact official release candidate: {expected}", flush=True)
    return archive


def verify_managed(state, expected):
    system = platform.system()
    name = "ninja.exe" if system == "Windows" else "ninja"
    found = shutil.which(name)
    require(found is not None, "Ninja missing from vfox-managed PATH")
    path = Path(found).resolve(strict=True)
    require(path.is_relative_to(Path(state).resolve()), f"Not vfox-managed Ninja: {path}")
    data = path.read_bytes()
    require(sha(data) == expected, "Installed binary differs from official pinned asset")
    check_binary(data, system)
    print(f"Managed native {path}: {expected}", flush=True)
    require(run([path, "--version"]).strip() == NINJA, "Wrong Ninja version")
    Path("build.ninja").write_text("build all: phony\n", encoding="utf-8")
    run([path, "-f", "build.ninja", "all"])


def main(release_directory=None, release_digest=None):
    system = platform.system()
    require(system in ASSETS, f"Unsupported native test platform: {system}")
    check_runner(system)
    suffix = ".exe" if system == "Windows" else ""
    vasset, vhash, nasset, nhash = ASSETS[system]
    vfox_data = binary_from_archive(official_archive("version-fox/vfox", VFOX, vasset, vhash),
                                    vasset, "vfox" + suffix)
    ninja_data = binary_from_archive(official_archive("ninja-build/ninja", NINJA, nasset, nhash),
                                     nasset, "ninja" + suffix)
    check_binary(vfox_data, system)
    check_binary(ninja_data, system)
    with tempfile.TemporaryDirectory(prefix="vfox-ninja-", dir=os.environ["RUNNER_TEMP"]) as d:
        root = Path(d).resolve()
        state, home, work = (root / name for name in ("state", "home", "work"))
        for path in (state, home, work):
            path.mkdir()
        env = os.environ.copy()
        for key in ("GITHUB_TOKEN", "GH_TOKEN", "__VFOX_CURTMPPATH"):
            env.pop(key, None)
        env.update(VFOX_HOME=str(state), HOME=str(home), USERPROFILE=str(home))
        exe = root / ("vfox" + suffix)
        exe.write_bytes(vfox_data)
        exe.chmod(0o755)
        archive = root / "plugin.zip"
        if release_directory is None:
            plugin_hash = package_plugin(archive)
        else:
            official = checked_release_package(release_directory, release_digest)
            shutil.copyfile(official, archive)
            plugin_hash = release_digest
        def vfox(*args):
            return run([exe, *args], cwd=work, env=env)
        require(re.search(r"(?<![\d.])1\.1\.1(?![\d.])", vfox("--version")), "Wrong vfox version")
        wait_for_rate_limit()
        require(sha(archive.read_bytes()) == plugin_hash, "Local plugin ZIP changed before installation")
        vfox("add", "--source", archive)
        available = vfox("search", "ninja")
        require(re.search(r"(?<![\d.])1\.13\.2(?![\d.])", available), "Ninja 1.13.2 not listed")
        vfox("install", "-y", "ninja@" + NINJA)
        # vfox exec can auto-install a missing explicit version. Confirm that
        # the preceding install already produced the expected native bytes.
        installed = [p for p in state.rglob("ninja" + suffix)
                     if p.is_file() and p.resolve().is_relative_to(state)]
        require(any(sha(p.read_bytes()) == sha(ninja_data) for p in installed),
                "Explicit installation did not create the expected Ninja binary")
        vfox("exec", "ninja@" + NINJA, "--", sys.executable, Path(__file__).resolve(),
             "--verify", state, sha(ninja_data))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--archive-name":
        print(archive_name())
    elif len(sys.argv) == 4 and sys.argv[1] == "--check-release-package":
        checked_release_package(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 4 and sys.argv[1] == "--verify":
        verify_managed(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 4 and sys.argv[1] == "--release-package":
        main(sys.argv[2], sys.argv[3])
    else:
        require(len(sys.argv) == 1, "Usage: native_arm64.py [--archive-name | --check-release-package DIRECTORY SHA256 | --release-package DIRECTORY SHA256]")
        main()
