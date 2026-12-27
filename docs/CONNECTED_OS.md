# Connected Haretic engineering build

This is the integrated R1 experiment. The app on the existing Haretic nightly still uses connectedLab. The two APKs have different signers and task structures. Never use the OS APK as a direct update to that installation.

## What boots

The dedicated variant has a single HOME activity, BookActivity. The OS watchdog recognizes a focused, device-owner HOME in a locked root task and pings its main thread. A stockLab-style HomeActivity with a second reader process would fail the watchdog's HOME check. The OS variant has no second watchdog service. Android handles ordinary HOME relaunch. A heartbeat timeout first attempts a restart, with a persistent reboot guard for repeat stalls. The host policy harness and AOSP task tests cover separate parts of this behavior. Only a booted patched system can demonstrate the combination.

The reader shares the connected story, cache, key vault, on-device inference logging and Firefly sound. There is no embedded API key or test book. Only INTERNET is requested. The DUMP-protected shell setup provider runs in the reader process and checks UID 2000. It accepts one credential and supports setup status and timing. Archive and inference export are compiled out. The device-owner receiver requires BIND_DEVICE_ADMIN. The reader waits for credential storage to unlock, active ownership, persistent HOME and a real locked task. An unauthorized HOME cannot provision itself.

The incremental delta adds the native registered-only side-click relay, enables its product property, sets short-press behavior to zero and defaults the five-press shortcut off as configured on the supervised R1. Existing system settings can override product defaults. Sleeping wake presses, injected input, held or canceled presses and non-reader sessions must not count. The relay preserves power-key processing. The wheel taskbar remains disabled. The kiosk disallows global actions while locked. The input overlay and OS framework have not run on physical hardware.

## Reproduce the engineering checks

Run these commands from the repository root after sourcing tooling/env.sh. Keep the dedicated signing key outside the repository and builder. Use the local owner's engineering signing credentials with apksigner. The following commands assume the resulting APK is at the indicated private path. The public fingerprint pins this specific engineering build.

```sh
android/gradlew -p android --offline :app:assembleConnectedOs :app:lintConnectedOs
python3 haretic/inspect_reader.py .local/do/connected/PrimerBook.apk \
  --cert-sha256 63397b19d5223c4d81a4a88080a1fec88a81ce1fb5b1725d4ad5db1d0ab3ce24
make test-host test-haretic build-stock-lab lint build
```

Use only the named disposable profiles with empty USB and ADB inventories. Fresh enrollment makes the test app the device owner on that AVD. Omit PROVISION on subsequent runs. The exact signed app stays unprovisioned for paid generation. The second profile uses a private build copy with INTERNET removed, mock transport, the Android debug signer and a nonworking synthetic token. No live requests are required. The profiles are AOSP API 37 controls at 480×640 and 186 dpi.

```sh
export HEADLESS=yes SERIAL=emulator-5606
python3 tooling/emulator/guard.py start
PROVISION=yes python3 tooling/emulator/connected_os.py
python3 tooling/emulator/connected_edges.py
python3 tooling/emulator/guard.py stop
export SERIAL=emulator-5608
python3 tooling/emulator/build_connected_fixture.py
python3 tooling/emulator/guard.py start
PROVISION=yes python3 tooling/emulator/connected_os.py
python3 tooling/emulator/connected_story.py
python3 tooling/emulator/guard.py stop
```

## Incremental rebuild from the archived workspace

The original 2026-12-27 12:24 UTC build workspace is a private archive. Its source, Git objects, compiler outputs, inputs, build scripts and logs are in 103 split parts. The compressed archive predates this connected delta. Its original SHA256SUMS digest is `1a114fea568504f991446fb7fccfe8f86ba865d2615eb13a39ff5a438f73c6a2`. Compare the digest before checking each part. Follow RESTORE.txt on a fresh dedicated Linux builder. Preserve /work, timestamps, build user, kernel prerequisites and project-specific sandbox configuration. Apply the delta before rebuilding. Do not sync or clean.

Stage the reviewed signed APK, haretic/linux/connected_incremental.py and haretic/power/primer-power.patch together under /work/inputs/connected-v1. The policy hunk is new. SystemUI and the watchdog are already present in the baseline. The tool checks all expected source hashes, works only as the build user and defaults to a dry run. The app uses a preprocessed Soong import to preserve the local signature. No key material is required on the cloud builder.

```sh
cd /work/inputs/connected-v1
apk_hash=4507a0e6e6f3458e02e0198d1eea71b0aea90c4e5c739228c8144463f26d4aac
python3 connected_incremental.py /work/android . "$apk_hash"
flock -n /work/.sync.lock python3 connected_incremental.py /work/android . "$apk_hash" --apply
/work/build.sh resume
```

On Linux run haretic/linux/check_partition_images.py with the Android tree, finished target-files ZIP and `--reader` signed input. It compares the saved partition bytes with the built images, checks development-key AVB descriptors and extracts EROFS as an unprivileged user to verify the packaged APK, services, properties, SystemUI and overlays. On the Mac run haretic/inspect_connected.py on the ZIP with `--expected-apk` pointing to the exact signed reader. The independent release gate is haretic/audit_image.py. An inventory generated from the same ZIP cannot establish release approval.

## Outstanding before deployment

AOSP emulator results cannot certify the R1 kernel, hardware, thermal behavior, native button delivery, system-server recovery, network setup or power consumption. The engineering build needs a supervised provisioning and recovery rehearsal, including how a fresh installation will establish owner, Wi-Fi, credentials and maintenance access. Removing and re-enrolling a test owner can briefly leave an unlocked task. Verify the actual foreground HOME and LOCKED state after reboot. A production build needs private signing for Android, APEX and AVB, an independently reviewed app and debug-tool inventory, and a verified return path. Neither the ZIP nor this guide authorizes a flash or relock.

## Verified package from December 27

| Check | Result |
| --- | --- |
| Linux incremental build | 238 of 238 actions, 42 minutes 42 seconds, exit 0 |
| Android framework and vendor interfaces | `m -j5 check-vintf-all` reported COMPATIBLE after 19 actions |
| Target files | `.local/do/connected/build-20261227-173342-target_files.zip`, 1,520,510,342 bytes |
| SHA-256 on builder and Mac | `3eab15e91878878811a0320b41c5c2f7e213e897ca9a174b53691c820c219f30` |
| Signed APK | Exact input matched the target-files copy and product filesystem. Soong reported PRESIGNED. |
| Native policy | Found the side-click dispatch, watchdog, timeout and reboot guard in services.jar. The product enables the relay. All 11 compiled input and SystemUI overlay values matched. |
| Verified Boot integrity | The development key verified vbmeta, boot, dtbo and all four protected filesystems. |
| Filesystem integrity | 915,456,000 bytes of dynamic images. EROFS checks passed on product, system, system_ext and vendor. |
| Release | Blocked by development trust. Physical runtime and recovery remain unverified. |

The original and connected ZIPs contain the same 80 top-level APK/APEX paths. PrimerBook and FrameworksResR1 are the two changed application payloads. Inventory equality is not an independent approval. Android reports a non-debuggable user build, yet it still uses platform test certificates, the development AVB key and test-key tags. The package contains adbd, tcpdump and simpleperf. Both adb_keys paths were symlinks to a missing product file. No preauthorized key was found at that target. The next release review must address those tools, duplicated ro.adb.secure declarations, trusted provisioning and signing across the platform.

## Restore the connected checkpoint

The Mac holds two private sets of parts outside Git. The folder names below are relative to the repository. Both RESTORE.txt files assume a fresh, isolated Linux workspace and a non-root build user. The local signing key is separate. Do not upload the repository, account credentials, device backup or signing directory.

| Layer | Parts | Compressed bytes | SHA-256 of SHA256SUMS |
| --- | ---: | ---: | --- |
| .local/do/cold | 103 | 109,831,488,096 | `1a114fea568504f991446fb7fccfe8f86ba865d2615eb13a39ff5a438f73c6a2` |
| .local/do/delta | 5 | 4,330,490,281 | `3bcb2ba77247a1c72fd6b7a0cb6cf8acb7d0d65b25581ef66e50941e4c1f54e8` |

To recover the completed connected build, verify and unpack the baseline first. Before running a build, verify and unpack the delta into the same fresh /work. Skip the source-editing script above when using both archives. It expects the original baseline. The overlay contains the already changed source, signed APK, compiler intermediates, logs and connected target files. It does not remove stale paths. Compare the restored tree with the NUL-separated relative paths in delta/paths.zst and investigate unexpected paths before resuming. Both layers were decompressed locally and the changed files were compared on the builder. A full restore to a new machine and a rebuild there remain untested.

For another incremental check in the restored environment, run `/work/build.sh resume` as builder and `m -j5 check-vintf-all` after lunch in the same environment. Confirm that the ZIP contains the expected signed reader. A full OS build is only needed for framework or system changes. Continue supervised UI testing on prebuilt Haretic with the matching connectedLab signer while the custom system is unvalidated.
