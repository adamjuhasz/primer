# Haretic increments for the R1

Use only the private non-root, Google-free Haretic 20261222-1654 release on the authorized engineering unit. Keep the original boot, DTBO, both LK payloads and logo. The installer still rewrites LK. Never disconnect during a write. See the [incident report](../../docs/INSTALL_VALIDATION.md). The earlier 012447 image is quarantined.

| Stage | Change | Required evidence before continuing |
|---|---|---|
| 0 | Official stock clean recovery | Home visible, authenticated USB shell, matching serial and verified boot digest, complete boot |
| 1 | New AVB development image over identical stock filesystems, matching the R1 kernel features | Verified archive, stock update rehearsal, observed first boot, active integrity checks, USB authorization retained, no resets |
| 2 | Focused short presses and hold-to-shut-down in Haretic's power policy, separately installed reader | Compare pristine and modified services, review preoptimization compatibility, test wake, click counts, shutdown, wheel, gestures and intentional launcher exit |
| 3 | Watchdog and Android artwork | Test ordinary and stalled startup separately, verify no relaunch on deliberate exit |

These are checkpoints. A failed comparison or first boot stops progression. Preserving the early Haretic splash is intentional. The loader, charging and power protections remain upstream.

## Verification baseline

Use a new private Linux directory as a non-root builder. STOCK is the verified extracted nightly, ANDROID contains the pinned external/avb and out/host/linux-x86 tools, and OUTPUT does not exist. The AOSP development key is publicly known. Keep the unit supervised. The baseline uses Android's standard hashtree generation without optional FEC. The kernel implements dm-verity and lacks DM_VERITY_FEC. Preserve salts and verify the complete data and tree hashes independently.

```sh
python3 haretic/increments/base.py "$STOCK" "$ANDROID" "$OUTPUT"
```

On the Mac, place images.json with the corresponding super.img and vbmeta.img in a new private directory. Other payloads come directly from the pinned nightly. Use the archived AOSP avbtool in .local/increments/host/android/external/avb and the same private inputs as the other host rehearsals.

```sh
source tooling/env.sh
python3 tooling/device/pack_increment.py "$DIRECTORY"
python3 tooling/device/check_increment.py "$ARCHIVE" --sha256 "$EXPECTED"
```

The original Haretic packer creates the archive. Validation independently extracts it in a temporary directory, checks the six files, authenticated boot and filesystem identities, original logical layout, complete sparse coverage and both installer modes on simulated storage. The official update mode leaves userdata and encryption metadata in place. It requires matching app and platform signers, a compatible system and a prepared clean fallback. Never infer a successful Android boot from the installer exit code.
