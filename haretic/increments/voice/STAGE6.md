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

## 0200 build · 2026-12-30 UTC

**HOST.** The restored build workspace matched the pinned revision, installed packages, five previous artifact sets, reports and Ninja history. The incremental services compile took 5 minutes 27 seconds. The prior JAR and profile were identical to the installed stage 5 pair. The ART boot classpath checksums matched. The final patch SHA-256 is `1edb06ff2acb592c8d245ce3ba85bd836c8e032965d15e397e20e09ac1102add`.

The first DEX report stopped at a change outside the window policy. Out of 57 changed records, 56 were in PhoneWindowManager or its nested classes. The other was `MidiService$Device.setDeviceServer`. A log literal moved from string index 65528 to 65538. Its instruction widened by one code unit. Independently checked all 36 adjusted label references and declarations, including branch targets and exception regions. After that one substitution and offset adjustment the disassembled methods matched exactly.

The [auditor](../dex/hold.py) only classifies this as encoding-only for the pinned pair, one method and exact transformation. It retains the raw change in the report. Any other change in that class blocks review. Tests also reject differences in registers, labels and strings. No changes to JAR resources or framework resource identifiers were found. Reviewed policy differences covered the settings observer, effective value in the dump, press ownership, timers, cancellation and compiler-generated callbacks. Logs and both reports are private under `.local/hold-build/`.

| Artifact | SHA-256 |
| --- | --- |
| services.jar | `58074084edbc7e0cd955954fac58c0c1fd28c75e047e7856a207dd90c47f1d5b` |
| services.jar.prof | `111c9dd46718001f929bb8d73d209e019e4360e2070bcb02eab6ccd718803ab9` |
| System EROFS payload | `83a8a59e4a527d38cc0f64b24b34e315037559a432252e8f6103c5f2ea9bb870` |
| 0200 super.img | `c1180fbbcb8b131797718738bdc42a543b6f40ecbd5144064fb2471d2858b443` |
| 0200 vbmeta.img | `2b3861e40ccede3c41c2729f6a0352fa0187b98cad7114d34c771b69dc05a60a` |
| 0200 boot metadata digest | `ffc1123f53c587123a4c7c4cce379ede49f24e24dc472c9d3dbc0f04ea3de0af` |
| 0200 stage 6 archive | `38c7362ec9edfbcccc8aafa80ae7186d042a0b668df22f81b05f3e6b7ee2ab9b` |
| 0210 stage 5 return archive | `98bbe6444f75aac97c1270d3a2ca2eb03d6a57a7601b6631e169f915cf010800` |
| 0210 boot metadata digest | `a5eb16e47f4c6c44aea1b241b9dbb568cf5dfa35e480e5c99ddf089f5fc94799` |

The private Mac packer ran `bash .local/hold-build/images 6` and `bash .local/hold-build/verify-both`. The first installed only the reviewed services JAR and profile into the host filesystem image and dropped 59 dependent preoptimizations. The stock boot, logo, DTBO and both LK payloads were retained. The second checked the independent system and archive digests and exercised Haretic 1.0.1 on temporary storage. Both updates passed all 16 operations and protected partition checks with 2,239,066,112 super bytes each. The installer identified 1750, then 0200, then 0210. The original images, reports and logs remain private.

The shared cancellation trace passed `python3 -B -m unittest haretic.tests.test_hold_to_talk -v` and `make test-reader` again. It includes a policy claim just after a second release, a claim on an already linked third down, a later triple and a single. The two claims emitted only cancellation before the new sequence. See [claim timing](../../../docs/BUTTON_GESTURES.md#system-priority-and-cancellation).
