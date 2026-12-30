# PrimerOS on Haretic

See the [hardware handoff](../docs/HARDWARE_SESSION.md) for the installed firmware and separate voiceLab reader. These development-key builds require adult supervision. Physical gestures and the forward return remain unverified.

- [Incremental build and package checks](increments/README.md) cover the pinned nightly, six stages and independent archive checks.
- [Stage 6](increments/voice/STAGE6.md) covers the configurable V3 relay, host checks and forward return to stage 5.
- [Stage 5 policy and evidence](increments/voice/STAGE5.md) covers the linked button protocol, services build and verified digests.
- [Recovery](../docs/RECOVERY.md) and [1800 forward return](increments/voice/RETURN.md) describe the limits of the tested host path.
- [Installation checks](../docs/INSTALL_VALIDATION.md) explain the failed integrated build and why the matching kernel and hashtree features matter.
- [Source replay](UPSTREAM.md) supports host comparisons only. It does not produce the supervised increment.

Use `make test-haretic` with the pinned host dependencies for offline checks. Keep signing material, release inputs and device backups outside version control.

## Integrate on a Linux builder

For source comparison only, use a fresh pinned checkout and follow the [source replay guide](UPSTREAM.md). Do not install the resulting integrated product.

### Reuse the matching hardware stack

For private engineering only, use the non-root, Google-free [Haretic nightly](https://github.com/haretic/release/releases/tag/haretic-20261222-1654-nightly) identified by asset name and SHA-256 in `sources.json`. Keep the archive and outputs outside source control. A checksum establishes file identity only. Distribution rights, device compatibility and a stock rollback route remain unverified.

On x86-64 Linux use an unprivileged account, a fresh scratch directory name, Python 3.10+, GNU tar, xz, simg2img and fsck.erofs. Run from the Android checkout before the integration below, with BUNDLE and ARCHIVE set to absolute paths and WORK set to a new, private path **outside** Android.

```sh
(cd "$BUNDLE" && sha256sum -c SHA256SUMS)
bash "$BUNDLE/linux/prepare_release.sh" "$ARCHIVE" "$WORK" "$PWD"
```

The helper verifies the archive before extracting only the release manifest, boot, DTBO and super. It checks the LP metadata and backup, reads only vendor_a from the raw super file, and unpacks EROFS without mounting it. It keeps the matching kernel, DT table, DTBO and 13 modules. The embedded config supplies Health flags. It never adopts the release ramdisk, bootloader, vbmeta or applications. The PowerVR build rules are reconstructed from the verified vendor files and HAL declarations. They still require link, graphics and suspend tests. The 113-entry inventory covers generated rules and imported material. Any mismatch stops integration. Treat an interrupted staging directory as incomplete and retry in a fresh checkout.
