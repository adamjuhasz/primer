# Haretic increments for the R1

**Current supervised configuration.** Check the [hardware session](../../docs/HARDWARE_SESSION.md) for the running firmware, separate voiceLab APK and matching recovery package. The commands here build or rehearse packages on a host. Do not replay a previous device session.

Use only the private non-root, Google-free Haretic 20261222-1654 release on the authorized engineering unit. Keep the original boot, DTBO, both LK payloads and logo. The installer still rewrites LK. Never disconnect during a write. See the [incident report](../../docs/INSTALL_VALIDATION.md). The earlier 012447 image is quarantined.

| Stage | Change | Required evidence before continuing |
|---|---|---|
| 0 | Official stock clean recovery | Home visible, authenticated USB shell, matching serial and verified boot digest, complete boot |
| 1 | New AVB development image over identical stock filesystems, matching the R1 kernel features | Verified archive, stock update rehearsal, observed first boot, active integrity checks, USB authorization retained, no resets |
| 2 | Focused short presses and hold-to-shut-down in Haretic's power policy, separately installed reader | Compare pristine and modified services, review preoptimization compatibility, test wake, click counts, shutdown, wheel, gestures and intentional launcher exit |
| 3 | Watchdog and Android artwork | Test ordinary and stalled startup separately, verify no relaunch on deliberate exit |
| 4 | Supervised voice relay on stage 3 | Review the new services build, unchanged artwork, forward update from 0900, recovery, authenticated input and ten-second shutdown |
| 5 | Raw reader button events on stage 4 | Verify the new services and profile, unchanged artwork, simulated stage 4 update, forward recovery, wake, tap recovery and separate shutdown hold |
| 6 | [Configurable speech and power holds](voice/STAGE6.md) | Match the firmware policy dump, V3 preset, system cancellation, compatible reader and rehearsed 1750 → 0200 → 0210 return |
| 7 | [Configurable side-button policy](voice/STAGE7.md) | Compatible V4 reader, settings and live policy verification, timed cancellation and rehearsal of 0200 → 0410 → 0420 |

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

## Subsequent packages

The [services procedure](services/README.md) builds successive services variants
against one verified source tree. Require the unmodified baseline JAR and
profile to match the release. Run the [DEX and framework comparison](dex/README.md)
and inspect compiled code before accepting any change. The private builder's
boot classpath differs from the release. Never import its preoptimized files.
Use [the guarded EROFS builder](erofs/README.md) with the reviewed JAR and
matching ART profile for each stage. Use the [artwork builder](artwork/README.md)
for stage 3. Stages 4 and 5 reuse that exact product filesystem. Both steps start with the pinned release.

After checking the rebuild log, pass the exact accepted system EROFS SHA-256
as SYSTEM_SHA to each command. Generate a new directory for every build.
The stage 3 product digest is pinned independently.

```sh
python3 haretic/increments/base.py "$STOCK" "$ANDROID" "$OUTPUT" \
  --stage 2 --system "$BUTTON_EROFS" --system-sha256 "$SYSTEM_SHA"
python3 haretic/increments/base.py "$STOCK" "$ANDROID" "$FINAL" \
  --stage 3 --system "$WATCHDOG_EROFS" --system-sha256 "$FINAL_SHA" \
  --product "$PRODUCT_EROFS"
```

Use the corresponding images.json and two changed installer images on the Mac.
Select the correct stage and reviewed digest for each package.

```sh
python3 tooling/device/pack_increment.py "$DIRECTORY" --stage "$STAGE" --system-sha256 "$REVIEWED_SHA"
python3 tooling/device/check_increment.py "$ARCHIVE" --sha256 "$EXPECTED" \
  --stage "$STAGE" --system-sha256 "$REVIEWED_SHA"
```

The builder uses fresh salts for changed filesystems. Verify the printed boot
digest for the exact candidate. Each stage must preserve the untouched stock
payloads, logical extents, AVB boot policy and all stock installer operations.
Do not substitute hashes from another build. The Haretic installer reads the
incremental channel from vbmeta. Android's original Haretic version string
alone cannot identify these updates.

## Stage 4 supervised voice trial

The [test R1](../../docs/HARDWARE_SESSION.md) previously booted the 1000-primervoice update from 0900 and retained its story. The separate [voiceLab APK](../../docs/PUSH_TO_TALK.md) consumes the new events. For this build, the 1100-restored forward recovery archive passed host rehearsal only.

Use the [optional services build](services/README.md#optional-fourth-comparison-for-a-supervised-voice-trial).
Complete the DEX, profile and preoptimization review before preparing a system
filesystem. Record the SHA-256 of the reviewed raw system EROFS as VOICE_SHA.
The builder and checker reject the previous stock, button and watchdog system
payloads. PRODUCT_EROFS must be the verified stage 3 raw product with SHA-256
`71eebdc7045584fe91cad22b855fe78568f92f018067092950973027dcc56e05`.
Use a new output directory on the Linux builder.

```sh
python3 haretic/increments/base.py "$STOCK" "$ANDROID" "$VOICE_OUTPUT" \
  --stage 4 --system "$VOICE_EROFS" --system-sha256 "$VOICE_SHA" --product "$PRODUCT_EROFS"
```

On the Mac, use a fresh directory with only the new images.json, vbmeta.img
and super.img. Set ARCHIVE to the resulting
`haretic-20261229-1000-primervoice-r1_bvN.tar.xz` path and EXPECTED to the
reviewed archive SHA-256 for the independent check.

```sh
source tooling/env.sh
PYTHONPATH=tooling/device:. python3 -B -m unittest tooling.device.test_increment -v
python3 tooling/device/pack_increment.py "$DIRECTORY" --stage 4 --system-sha256 "$VOICE_SHA"
python3 tooling/device/check_increment.py "$ARCHIVE" --sha256 "$EXPECTED" \
  --stage 4 --system-sha256 "$VOICE_SHA"
```

The primervoice channel keeps the same 72-byte AVB property body as the
nightly and `haretic-20261228-0900-restored`. Validation checks update
eligibility from stage 3 and simulates the update with the 0900 installed
version in addition to the stock simulations. This checks the installer
sequence only. The 0900 archive is older than stage 4. Prepare and verify a
forward recovery path separately before any installation.

## Stage 5 supervised raw button trial

Review the [stage 5 services build](services/README.md#optional-fifth-comparison-for-raw-side-presses),
DEX, profile and EROFS evidence before accepting RAW_SHA for the new raw
system payload. The stage 5 builder and checker reject the nightly, button,
watchdog, voice and earlier 1700 system payloads. Use the exact stage 3 product above.
On the Linux host, use a new output directory.

```sh
python3 haretic/increments/base.py "$STOCK" "$ANDROID" "$RAW_OUTPUT" \
  --stage 5 --system "$RAW_EROFS" --system-sha256 "$RAW_SHA" --product "$PRODUCT_EROFS"
```

On the Mac, place images.json, super.img and vbmeta.img in a fresh directory.
Set ARCHIVE to the new `haretic-20261229-1750-primerlink-r1_bvN.tar.xz` path
and EXPECTED to the archive digest reviewed before the independent check.

```sh
source tooling/env.sh
PYTHONPATH=tooling/device:. python3 -B -m unittest tooling.device.test_increment -v
python3 tooling/device/pack_increment.py "$DIRECTORY" --stage 5 --system-sha256 "$RAW_SHA"
python3 tooling/device/check_increment.py "$ARCHIVE" --sha256 "$EXPECTED" \
  --stage 5 --system-sha256 "$RAW_SHA"
```

Validation additionally simulates the update from the preceding 1000-primervoice
version. Verify the exact running build independently. Earlier
recovery archives predate 1750, so prepare and verify a forward recovery
path before any installation. The simulation cannot establish physical boot,
button behavior or data retention. The separate hardware record documents the observed boot.

The [1800 stage 4 recovery package](voice/RETURN.md) has a separate offline builder, verifier and file-backed rehearsal. Verify both package hashes independently before rehearsing the two updates.

## Stage 6 configurable speech and shutdown

Apply [stage 6](voice/STAGE6.md) to the verified stage 5 services tree. Use the same original artwork filesystem. Set `HOLD_EROFS` and `HOLD_SHA` to the reviewed system payload and its digest. In the same isolated Linux image as stage 5, build into a new directory.

```sh
python3 -B /tools-src/base.py /stock /tools /lab/base6-hold \
  --stage 6 --system "$HOLD_EROFS" --system-sha256 "$HOLD_SHA" --product "$PRODUCT_EROFS"
```

Use a fresh private host directory with the resulting `super.img`, `vbmeta.img` and `images.json`. After packing, compare the archive digest with the independent [build record](voice/STAGE6.md#0200-build--2026-12-30-utc) for this build.

```sh
python3 tooling/device/pack_increment.py "$DIRECTORY" --stage 6 --system-sha256 "$HOLD_SHA"
python3 tooling/device/check_increment.py "$ARCHIVE" --sha256 "$EXPECTED" \
  --stage 6 --system-sha256 "$HOLD_SHA"
```

Rehearse 1750 → 0200 → 0210 with the [stage 6 recovery steps](voice/STAGE6.md#rebuild-and-review). The earlier 1800 return cannot update 0200. Check the compatible APK on the old firmware before changing the system. Later changes between the two [button presets](../../tooling/device/BUTTON_LAYOUT.md) require only an authorized settings update.


## Stage 7 gesture policy

Use [the stage 7 comparison](voice/STAGE7.md#build-and-verify) and the same isolated host workflow as stage 6, with a fresh output directory, the reviewed stage 7 services pair and the unchanged artwork payload. Do not reuse the 0200 system digest or 0210 return.

```sh
python3 -B /tools-src/base.py /stock /tools /lab/base7-gestures \
  --stage 7 --system "$GESTURES_EROFS" --system-sha256 "$GESTURES_SHA" --product "$PRODUCT_EROFS"
```

Package `super.img`, `vbmeta.img` and `images.json` from that output in a fresh directory on the Mac. Check the [archive and recovery records](voice/STAGE7.md#build-record) before installation.

```sh
python3 tooling/device/pack_increment.py "$DIRECTORY" --stage 7 --system-sha256 "$GESTURES_SHA"
```

After the V4 update, use the [gesture policy tool](../../tooling/device/GESTURE_POLICY.md) to change the timings and bindings. No new build is necessary for supported values.
