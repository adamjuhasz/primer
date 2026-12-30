# Stage 7 configurable gestures

The [stage 7 patch](gestures.patch) layers over the unmodified [stage 6 policy](STAGE6.md). Use the [Mac tool](../../../tooling/device/GESTURE_POLICY.md) for later changes. The [hardware record](../../../docs/HARDWARE_SESSION.md) identifies the running pair and recovery path. A reader that understands V4 must be installed before this firmware.

## Contract

Keep the timing rules and system bindings in one protected Android global setting. A [versioned contract](../../../contracts/primerlink-v4.json) defines the order and bounds of 17 decimal values. Only Android reads the setting. On a settings refresh the policy parses a bounded string with no coercion. Missing or malformed configuration selects the compiled defaults. The Mac refuses an ambiguous setting or a mismatch with the policy dump. V4 ignores the V3 setting. Preserve the prior file if returning to V3.

Each new sequence captures an immutable policy. The input thread links presses and the policy handler claims shutdown or a reserved short release. Every event delivered to the app carries the snapshot and the identity of the sending system. The detector and speech gate keep the same timing throughout the hold. See [input ordering and cancellation](../../../docs/BUTTON_GESTURES.md#primerlink-v4).

## Build and verify

1. Restore the pinned [stage 5 cache](../services/CACHE.md). Use its own verifier for that checkout. Stage the new services scripts and patch chain in a separate directory on the Linux builder.
2. As the unprivileged builder run the commands below. The first verifies the predecessor and both patch hashes. The second reproduces and checks the 0200 services pair before building the 0410 pair. Preserve both reports, the services artifacts, the corresponding framework resources and boot classpath checksums. For a matching completed 0200 checkout, use `--from-hold` on both commands. Only use `--retry` after inspecting an interrupted stage 7 compile on the same pinned sources.
3. On the host compare the actual output hashes to the reports, then run the [DEX audit](../dex/gestures.py) on the new JAR. Review every changed record. Both REVIEW and BLOCKED exit nonzero. Stop on an unexplained difference.
4. Assemble the [incremental update](../README.md) using the reviewed system payload and original artwork. The 0210 return predates this update. Prepare the 0420 return separately and simulate the round trip with the stock installer before servicing hardware.

```sh
cd /work/android
flock -n /work/.sync.lock python3 -B /stages7/haretic/increments/services/gestures.py
flock -n /work/.sync.lock python3 -B /stages7/haretic/increments/services/gestures.py --build
```

From the repository root on the Mac use the reviewed local paths and independent pins.

```sh
source tooling/env.sh
make test-reader build-voice-lab test-host
python3 -B haretic/increments/dex/gestures.py "$JAR" --framework "$FRAMEWORK" > "$REPORT"
```

After manual review and packaging, run the host checks.

```sh
python3 -IBu tooling/device/restore_voice.py --stage 7
python3 -IBu tooling/device/restore_voice.py --stage 7 --verify-sha256 "$RETURN_SHA"
python3 -IBu tooling/device/check_increment.py "$ARCHIVE" --sha256 "$ARCHIVE_SHA" \
  --stage 7 --system-sha256 "$SYSTEM_SHA"
python3 -IBu tooling/device/rehearse_key.py --stage 7 --system-sha256 "$SYSTEM_SHA" \
  --key-archive "$ARCHIVE" --key-sha256 "$ARCHIVE_SHA" --return-sha256 "$RETURN_SHA"
```

## Build record

The 0410 package uses the name `primergesture` to fit the existing version descriptor. The 0420 forward return uses the exact system, system_ext, vendor and product filesystems from 0200 with newer metadata. It requires working installer access. A simulated update does not prove physical recovery.

| Artifact | SHA-256 |
| --- | --- |
| Stage 7 patch | `9acdaf69f09b9e1a81980c302a896e454fc0d9c7902ab470df0d4e17cb1f1333` |
| Patched PhoneWindowManager.java | `99f5d945590cb4a88e973e6f68047808b34c363f11699820fe2a37a0b2badabb` |
| 0410 services.jar | `66582d5795c46a2f1df50a34510d2f91a33e62774b042dc39373612a681a5d4c` |
| 0410 services.jar.prof | `e642751bd4e3e7f0b9d1e7733ebfdfe5dec102047ffad5f7b277c9f498323db1` |
| Reviewed DEX comparison | `750215b7fef4d0d9f4729bd837ebed68c39458b32890e37c76677ec5dadef42f` |
| System EROFS before AVB | `b4df124c6545445db50fb664ad652a86436db2a43d9ed7c670b0bdfeeda90418` |
| 0410 super.img | `0085be6cb82f66ee2675bcee7c47d3bee0492b75c3079bfb72973dd0c6dcb820` |
| 0410 vbmeta.img | `4fc966494fd8ea2c4da78f23b13512a81f1e1659e0666f710c90b52389d74ac5` |
| 0410 update archive | `b8d3f9663f992b8f3295c7901cfdbecccbdce69353649aa660026bcd6281c782` |
| 0410 boot metadata digest | `1bba8f8a9cb44a05edfa7e0b5865fbd6d61843af2c851c9ad113dfaf380cb218` |
| 0420 forward return | `9f99993ec20a136cb5a7084e5f6bf8073754d2df61be00201a382f7435d18231` |
| 0420 boot metadata digest | `83ede3fb1768e316b7ce6df27b9df3f60942e00871adfd8b7b45de85094df484` |
