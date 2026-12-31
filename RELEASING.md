# Releasing the Ninja plugin

Use a manually gated release until an automated publisher has an equivalent
native installation gate. Keep versioned assets immutable, and publish only
the exact archive proven by the test run.

## 1. Prepare a candidate

- In a reviewed candidate commit, bump the standalone `PLUGIN.version`
  assignment in `metadata.lua` to the new stable version (`X.Y.Z`, without
  the `v` prefix). Leave `PLUGIN.manifestUrl` pointed at this repository's
  `releases/download/manifest/manifest.json`. The planned release tag is
  `vX.Y.Z`; the matching artifact is `vfox-ninja-X.Y.Z.zip`.
- Use a clean checkout of this exact candidate. Record the full commit SHA.
  Check the version is not already published and that no other release is
  in progress. Never reuse a published version or move an existing version tag.
- Run the regression tests (Lua 5.4 and Python 3, from plugin repository root):
  ```shell
  lua5.4 tests/asset_mapping.lua
  lua5.4 tests/release_list.lua
  python3 -m unittest discover -s tests -p test_release_package.py
  ```
- The manual workflow builds the official deterministic packager on the exact candidate. To reproduce the package locally, use a separate checkout of
  [version-fox/plugin-manifest-action v1.0.3](https://github.com/version-fox/plugin-manifest-action/tree/2500d6ff4696c30a2ae652bdcbecc96b238a5b42),
  verify that its exact commit is `2500d6ff4696c30a2ae652bdcbecc96b238a5b42`.
  Use the Go version specified by its `go.mod`. With sibling directories
  `plugin/` (the candidate checkout) and `release-tool/` (the pinned tool),
  run from `release-tool/`:

  ```shell
  go run ./cmd/plugin-release check --source ../plugin --repository thsekopo-commits/vfox-ninja --out ../candidate-out
  ```

  This read-only check writes a deterministic versioned ZIP and
  `manifest.json` to the output directory; it does not change metadata,
  commits, tags or releases. Its validation covers the runtime plugin layout,
  metadata and Lua hook definitions, not native SDK behavior.

## 2. Verify the exact candidate

1. In Actions, manually dispatch the `Native ARM64 installation` workflow on
   the exact candidate ref (`.github/workflows/native-arm64.yml`). Check the
   run commit SHA. The fast unit job runs on main pushes, pull requests, and
   manual runs; packaging and native ARM64 jobs are manual release gates.
   Require successful unit, package, and both native Linux/Windows ARM64 jobs. Record the workflow run URL, commit SHA and ZIP SHA-256. Require
   the native tests to install from the package job's downloaded ZIP, not a
   separately rebuilt local archive. Preserve the ZIP and manifest from that
   run before its artifacts expire.
2. If you reproduced the official local package, compare it with the CI
   package byte-for-byte. Regardless, publish the actual tested CI artifact.
   Ensure the ZIP digest equals the manifest's `sha256` and the digest
   reported by the native tests. Check the manifest name, version,
   homepage, stable manifest URL and exact versioned ZIP URL; reject any
   mismatch. Check ZIP CRC, member list, and runtime bytes against the
   candidate checkout. The official packaging allowlist covers
   `metadata.lua`, `hooks/`, `lib/`, `bin/` (if present), and license;
   README, test fixtures and workflows are not bundled.
3. Record tested SDK versions, vfox version, OS and architecture; do not claim
   a platform that did not run. Check for source changes since testing. If
   runtime source or the planned tag/metadata changed, repeat the gate.
   Never publish a ZIP that differs from the tested ZIP.

## 3. Publish the versioned release

1. Push the reviewed candidate through the normal repository review process.
   Confirm the version tag `vX.Y.Z` identifies that exact commit and that
   the tag did not exist before creating it. In the repository's GitHub
   Releases page, create a draft release associated with that exact version
   tag (not the mutable `manifest` tag).
2. Attach the tested `vfox-ninja-X.Y.Z.zip` and the tested `manifest.json`
   without modification. Include a changelog and links to the native test
   evidence. Only publish after checking both attachment names and hashes.
3. Independently download both public assets from
   `releases/download/vX.Y.Z/` (not GitHub's automatically generated source
   archives). Verify the downloaded manifest is byte-identical to the tested
   manifest and that the downloaded ZIP is byte-identical to the tested ZIP,
   including its SHA-256 and expected archive members. Confirm the tag
   resolves to the tested candidate commit. Do not continue if any check
   fails.

## 4. Advance the stable manifest

1. Preserve the previous public stable manifest and its checksum before
   changing anything. Confirm this release is still the intended newest
   stable version and that the old stable manifest has not changed since
   starting publication. Do not overwrite a newer manifest from another
   completed release.
2. Edit the existing GitHub release for the special `manifest` tag and replace
   its `manifest.json` attachment with the **exact** independently verified
   version release manifest. Do not delete the versioned release or move any
   published version tag. Stable attachment replacement may cause a brief
   availability gap.
3. Independently download the [stable manifest](https://github.com/thsekopo-commits/vfox-ninja/releases/download/manifest/manifest.json)
   again, compare its bytes to the version manifest, and download its
   `downloadUrl` to check ZIP integrity against `sha256`. Verify the public
   registry's source and generated manifest when available; the registry
   migration PR is separate and its generated files must not be manually
   edited in this repository.
4. If an upload fails, first verify the current public state; retry with the
   same exact verified bytes. Restore the saved stable manifest only if the
   candidate cannot be made valid, it is still safe to restore (no newer
   release has advanced the pointer), and the previous versioned downloads
   still match it. Re-check the stable pointer after recovery. If an
   already-published release is defective, do not replace its assets or
   mutate its tag. Publish a higher-version corrective release through
   this same gate. Moving the stable pointer back does not downgrade
   plugins already installed by users.

## Optional future publisher automation

The upstream [shared publishing guide](https://github.com/version-fox/plugin-manifest-action/blob/2500d6ff4696c30a2ae652bdcbecc96b238a5b42/README.en.md)
documents PR checks, manual dispatch for stable versions, and tag-based
publishing via reusable workflows. Its [example workflow](https://github.com/version-fox/plugin-manifest-action/blob/2500d6ff4696c30a2ae652bdcbecc96b238a5b42/example-workflow.yml)
is not currently installed here. The shared publisher uses the caller's
`GITHUB_TOKEN` with `contents: write` for publication; validation needs read
access only. It verifies version assets and updates the mutable manifest,
protecting against older retries downgrading the pointer.

The stock example can publish immediately on version dispatch or tag pushes.
Do not enable it unmodified here: the native test and exact-artifact checks
above must gate publication, including retries. Until that equivalent gate
is integrated and verified, use the manual process above. No personal token
or manual package rebuilding is required.
