# Stage 6 configurable speech and power holds

Stage 6 applies [one patch](hold-to-talk.patch) on top of the [stage 5 physical relay](STAGE5.md). The [contract](../../../contracts/primerlink-v3.json) adds the layout to every hardware event. The reader accepts either firmware. An older APK that only understands V2 will miss V3 side-button events. Install and check the compatible APK before updating the firmware.

## Behavior

The [control guide](../../../docs/BUTTON_GESTURES.md#primerlink-v3) describes the two presets and the [Mac command](../../../tooling/device/BUTTON_LAYOUT.md) changes them without recompiling. A setting change applies to the next fresh sequence. The observer caches it outside input dispatch. The policy dump reports the effective value, so a registered reader on old firmware cannot be mistaken for a configurable device.

A system claim cancels the reader's provisional sequence without waiting for a response. A power hold claims at the first verified sample. Its ten-second callback still requires the original physical input and a valid focus session. Release or a different press revokes that callback. A speech hold never schedules it. The physical power controller remains unchanged.

The default assigns a fresh hold to speech and click-then-hold to shutdown in the awake locked reader. The alternate swaps those two. A tap from sleep wakes only. Holding from sleep or a known non-Primer window keeps the direct power fallback. Ambiguous window ownership cannot arm a fresh shutdown while awake.

## Rebuild and review

1. Restore the [pinned private stage 5 workspace](../services/CACHE.md). Use the original scripts for its checks. Use a separate staging directory for the current scripts. Match builder identity, compiler packages, sandbox and resource limits.
2. As the unprivileged builder, run the following preflight and incremental compile. Both reject an unverified predecessor or existing outputs. Preserve the results, both reports and the matching framework resources.

```sh
cd /work/android
flock -n /work/.sync.lock python3 -B /stages6/haretic/increments/services/hold.py
flock -n /work/.sync.lock python3 -B /stages6/haretic/increments/services/hold.py --build
```

3. Compare the stage 5 JAR, profile, report and ART boot classpath against the original. Match the new JAR and profile to the stage 6 report and the patch digest. Run the [DEX audit](../dex/hold.py) with the new JAR and matching framework resources. Inspect every unexpected difference. A REVIEW result still needs manual review and exits nonzero.
4. Follow the [incremental packer](../README.md) with stage 6 and the reviewed system digest. Keep the original product artwork. Verify the two replacements, 59 omitted preoptimizations, EROFS contents, integrity trees, protected images and archive. Use Haretic 1.0.1 update semantics. The stock installer writes the same LK bytes. No preloader or clean install.
5. On the Mac prepare a separate newer return using the exact 1750 filesystems. The earlier 1800 return is too old. Rehearse the full path on sparse simulated storage before servicing an R1. These commands are host-only. Verify each hash independently.

```sh
python3 -IBu tooling/device/restore_voice.py --stage 6
python3 -IBu tooling/device/restore_voice.py --stage 6 --verify-sha256 "$RETURN_SHA"
python3 -IBu tooling/device/rehearse_key.py --stage 6 --system-sha256 "$SYSTEM_SHA" \
  --key-archive "$ARCHIVE" --key-sha256 "$ARCHIVE_SHA" --return-sha256 "$RETURN_SHA"
```

## Verification

Run `make test-reader build-voice-lab test-host`. The Java policy and Kotlin reader share traces for a 12.1-second direct hold, a claimed double-click suppressing a third tap, a later ordinary triple and a confirmed single. A synthetic claim exercises system priority. It does not install a system double-click shortcut.

See [status](../../../docs/STATUS.md) and the [hardware record](../../../docs/HARDWARE_SESSION.md) for the actual installed version. Host tests cannot prove physical button timing, a hard reset threshold, successful installation or recovery on the device.
