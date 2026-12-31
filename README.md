# vfox-ninja

Ninja build tool plugin for [vfox](https://vfox.dev/).

## Installation

### Registry or direct installation

The registry maintenance transition is tracked in [version-fox/vfox-plugins PR #94](https://github.com/version-fox/vfox-plugins/pull/94). Use the registry command only after the PR has merged and the generated [Ninja registry manifest](https://github.com/version-fox/vfox-plugins/blob/main/plugins/ninja.json) points to a release in this repository:

```shell
vfox add ninja
```

Before then (or if a registry mirror is stale), install directly from this repository:

1. Open the [current stable manifest](https://github.com/thsekopo-commits/vfox-ninja/releases/download/manifest/manifest.json).
2. Check that its name is `ninja` and its `downloadUrl` points to a versioned ZIP in this repository. Download that ZIP and verify its SHA-256 against the manifest's `sha256` before installing. For example, for the verified v0.1.1 release:

   ```shell
   # Linux
   sha256sum vfox-ninja-0.1.1.zip
   # macOS
   shasum -a 256 vfox-ninja-0.1.1.zip
   ```

   On Windows PowerShell:

   ```powershell
   Get-FileHash .\vfox-ninja-0.1.1.zip -Algorithm SHA256
   ```

   The example v0.1.1 ZIP has SHA-256 `a11a3434ca5dab0a39bfce557143cb6925dd106d44a747d53deae7890926c748`. For newer releases, use that release's actual filename and digest; do not reuse this checksum.
3. From the directory containing the verified ZIP, add that local archive (replace the example version with the downloaded version):

   ```shell
   vfox add --source ./vfox-ninja-0.1.1.zip
   ```

   `--source` accepts the plugin archive, not its JSON manifest. See the [vfox plugin commands](https://vfox.dev/usage/plugins-commands.html).
4. Use `vfox info ninja` to confirm the plugin version matches the manifest and its homepage is `https://github.com/thsekopo-commits/vfox-ninja`. Then install the Ninja SDK version you need, for example:

   ```shell
   vfox search ninja
   vfox install ninja@1.13.2
   vfox exec ninja@1.13.2 -- ninja --version
   ```

### Migrating an existing v0.1.0 installation

The original [v0.1.0 metadata](https://github.com/leoliu0605/vfox-ninja/blob/v0.1.0/metadata.lua) incorrectly points `manifestUrl` at the generic vfox plugin template instead of Ninja. During the transition, `vfox update ninja` has been observed reporting "ninja is already the latest version" even for v0.1.0. Do not assume that message means the migration happened.

With vfox 1.1.1, the registry is consulted before the installed plugin's manifest URL when no explicit update URL exists. Once your registry points to the maintained release, you can try `vfox update ninja` and check `vfox info ninja`; if the version and homepage confirm the new plugin, no removal is needed. Otherwise, remove and re-add the plugin as follows.

**Warning: `vfox remove ninja` removes the existing plugin and all its managed Ninja installations, and clears the global version selection.** It is not a data-preserving update. Do not remove it until you are ready to reinstall your required versions.

1. Record all installed and selected versions using `vfox list ninja` and `vfox info ninja`. Save your project/global version selections and aliases, and record any linked/custom installations and their original paths (see `vfox info ninja@VERSION`). Back up any local modifications or data stored in the managed installation directories outside vfox's managed paths. Download and verify the new plugin ZIP first using the direct instructions above.
2. When ready, run `vfox remove ninja` and review the confirmation prompt; do not bypass the confirmation.
3. Re-add using the verified local archive as above, or use `vfox add ninja` only when the registry manifest is known to point to this repository.
4. Reinstall every version you recorded, for example `vfox install ninja@1.12.1` and `vfox install ninja@1.13.2` if those were installed. Restore linked/custom installations and your version selections/aliases as appropriate, verify the required versions with `vfox list ninja`, and verify their actual executable with `vfox exec ninja@VERSION -- ninja --version`.

The [vfox command documentation](https://vfox.dev/usage/plugins-commands.html#remove) and [vfox 1.1.1 removal implementation](https://github.com/version-fox/vfox/blob/v1.1.1/internal/manager.go#L249-L324) describe removal semantics.

## Compatibility evidence

The published [v0.1.1 release](https://github.com/thsekopo-commits/vfox-ninja/releases/tag/v0.1.1) fixes ARM64 archive-name selection. The [native CI run](https://github.com/thsekopo-commits/vfox-ninja/actions/runs/52961325386) verified installation of Ninja 1.13.2 on Linux ARM64 and Windows ARM64 using vfox 1.1.1 and the exact published plugin ZIP. The executable architecture, archive digests, explicit installation, managed PATH, version, and a small build were checked.

The [independent registry maintainer review](https://github.com/version-fox/vfox-plugins/pull/94#pullrequestreview-6575526601) reports successful installation of both Ninja 1.12.1 and 1.13.2 from the v0.1.1 ZIP with vfox 1.1.1 on Linux x64, Linux ARM64, Windows x64 and Windows ARM64, and verification of registry generation. macOS was not run because a runner was unavailable. This is evidence for v0.1.1 and those specific SDK/runtime versions, not a native test result for every OS/version or for later plugin releases.

## Maintenance

This repository continues the original Apache-2.0 licensed plugin from [leoliu0605/vfox-ninja](https://github.com/leoliu0605/vfox-ninja), retaining its original Git history and license. See the [registry transition issue #92](https://github.com/version-fox/vfox-plugins/issues/92), open plugin issues and the current releases. Development is AI-assisted; changes and their verification should be reviewed, and release evidence is linked in the registry pull request.

See [RELEASING.md](RELEASING.md) for the release and stable-manifest update procedure.
