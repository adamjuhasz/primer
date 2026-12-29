# Connected Haretic engineering build

**Historical build 012447 failed to boot.** See [first-stage mount compatibility](INSTALL_VALIDATION.md). The supervised R1 uses the later [three Haretic increments](../haretic/increments/README.md) with a separate reader. Start with the [controls guide](R1_CONTROLS.md) for that device.

This is the integrated R1 experiment. The separate app for the Haretic nightly uses connectedLab. The two APKs have different signers and task structures. Never use the OS APK as a direct update to that installation.

For a fresh build or upstream update, use the [connected source composition guide](../haretic/UPSTREAM.md). It stages the source changes in a single pass. The incremental instructions below describe earlier checkpoints and should only be used on the exact baseline named in each section.

## Intended startup

The dedicated variant has a single HOME activity, BookActivity. The OS watchdog recognizes a focused, device-owner HOME in a locked root task and pings its main thread. A stockLab-style HomeActivity with a second reader process would fail the watchdog's HOME check. The OS variant has no second watchdog service. Android handles ordinary HOME relaunch. A heartbeat timeout first attempts a restart, with a persistent reboot guard for repeat stalls. The host policy harness and AOSP task tests cover separate parts of this behavior. Only a booted patched system can demonstrate the combination.

The reader shares the connected story, cache, key vault, on-device inference logging and Firefly sound. There is no embedded API key or test book. Only INTERNET is requested. The DUMP-protected shell setup provider runs in the reader process and checks UID 2000. It accepts one credential and supports setup status and timing. Archive and inference export are compiled out. The device-owner receiver requires BIND_DEVICE_ADMIN. The reader waits for credential storage to unlock, active ownership, persistent HOME and a real locked task. An unauthorized HOME cannot provision itself.

The incremental delta adds the native registered-only side-click relay, enables its product property, sets short-press behavior to zero and defaults the five-press shortcut off as configured on the supervised R1. Existing system settings can override product defaults. Sleeping wake presses, injected input, held or canceled presses and non-reader sessions must not count. Short clicks preserve the normal wake path. The wheel taskbar remains disabled. The kiosk disallows global actions while locked. The input overlay and OS framework have not run on physical hardware.

## Single side click

The [1750 button relay](BUTTON_GESTURES.md) lets Android group presses and explicitly confirm clicks. The older stage 4 registered-only power relay supplies completed short presses. On stage 4 the connected reader waits 750 ms after the first release arrives, allowing up to 350 ms between presses, 350 ms for the next press and 50 ms scheduling margin. A second broadcast cancels the pending action. A valid third click resets the story. Single clicks reuse the tap path, including branching, pacing, sound and animation. Focus, session, page, wait state and launcher slider checks prevent a delayed click from starting a request in a changed reader. A wake press stays wake-only. No OS policy change is required on a build that already supplies the relay.

## Swipe to the launcher

The connected editions support [a two-stroke exit](R1_BOOK.md#leaving-the-book). The reader only accepts it on a visible page and validates a single enabled, exported system HOME from com.android.launcher3 before leaving lock task. The stock nightly supplies Quickstep. The custom build uses Haretic’s Launcher3QuickStep and its LauncherR1 overlay. The only change in the launcher source is the HOME filter priority of −10. The default wheel controls in the reader remain unchanged. Primer remains the preferred HOME. Android can ask for a device credential when lock task ends. The reader only requests dismissal of the swipe screen on devices without a secure lock.

A successful exit removes the complete task, including the stock recovery root. Android can retain cached processes. The app icon starts a fresh HOME through normal resolution, so Android classifies Primer as HOME when the watchdog checks it. The launcher is available to anyone who completes the gesture. Keep this build supervised.

For the connected, USB-enabled, branded Linux checkout, run `python3 haretic/linux/launcher.py /work/android` as the build user. The script checks the pinned product, app override and Haretic Quickstep manifest. Repeat with `--apply` under the build lock before rebuilding target files with the signed connectedOs APK. Include `--launcher` with both the Linux partition checker and Mac USB audit. The original single-HOME audit remains the default.

## From boot to the first picture

The early image, Android startup animation and native reader share artwork. See [the artwork inputs](../haretic/README.md#primer-artwork). The kernel keeps the nightly hardware stack and requests framebuffer logo suppression. Verify the visible handoff on hardware, including whether the display blanks during driver takeover. Leave safety warnings and charging displays intact.

Both themes select `/product/media/primer.zip`. The animation can exit the star loop as soon as Android signals completion. The reader draws the exact final frame while waiting for unlocked storage, verified lock task and the first local page. Once the page is available the two sides of the book expand into it over 420 ms. This adds no minimum logo hold or network request. A touch or wheel input can finish the transition immediately. Sleep cancels active animation and ordinary wake does not replay it.

On the Linux builder, pass `--branding /path/to/bootanimation.zip` to the partition checker with the corresponding `shutdownanimation.zip` in the same folder. It verifies the product selector, three media files and kernel command line. The separate logo image is outside Android target-files and the previous restricted installer refuses it.

## Hold the side button for 10 seconds to shut down

On the PrimerOS shutdown build, hold the R1 side button continuously for ten seconds. Android requests an orderly power-off without a confirmation dialog. Releasing earlier cancels the timer. Short presses still wake a sleeping R1 and only short clicks in the active reader can reset the story. The ten-second action also works independently of reader focus by design. Neither a stuck kernel nor a frozen system server can be recovered by this software timer.

The implementation belongs to Android's PhoneWindowManager in [the power patch](../haretic/power/primer-power.patch). It is enabled by the Primer product property. The framework observes down and up before focused-window routing, skips the intermediate long-press action and wheel hint, and uses Android uptime for the deadline. The kiosk keeps its existing restrictions. The book receives no shutdown permission. The Haretic nightly, the connectedLab APK and PrimerOS build 194123 lack this change.

For a fresh source checkout apply the power patch as described in [the build instructions](../haretic/README.md). For the private 194123 checkpoint, the incremental patch is in `.local/do/power/hold.patch`. Check the input PhoneWindowManager.java SHA-256 against `c7a3a576b0f0ab038423f54650b07c5b3c02eb307340f2724e914d43227bcb3d`. After applying the incremental patch under frameworks/base, require `f62fb3bf6e9ebe806d2394f75c816def5dfb3a5ab9624d36c1107b283d69463b`. Rebuild target files and run check-vintf-all. The Mac image inspection command takes `--require-power-hold` for this build.

Physical validation remains pending. On a supervised, booted PrimerOS unit with no active installer or storage operation, verify a short wake, three brief clicks, a nine-second release without a menu, a continuous ten-second hold to orderly shutdown, then normal boot and locked HOME. Verify a hold beginning with the screen off separately. Disconnect USB for the power-off observation to exclude charger-driven startup. ADB key injection is excluded by design.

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
export SERIAL=emulator-5612
python3 tooling/emulator/build_connected_fixture.py
python3 tooling/emulator/guard.py start
PROVISION=yes python3 tooling/emulator/connected_os.py
python3 tooling/emulator/connected_story.py
python3 tooling/emulator/connected_opening.py
python3 tooling/emulator/guard.py stop
```

Use the following fresh, isolated profiles for the launcher tests. The second one exercises the stock two-process task and heartbeat. Both use the emulator's Quickstep launcher.

```sh
export HEADLESS=yes SERIAL=emulator-5614
python3 tooling/emulator/build_connected_fixture.py
python3 tooling/emulator/guard.py start
PROVISION=yes python3 tooling/emulator/connected_exit.py
python3 tooling/emulator/guard.py stop
export SERIAL=emulator-5616
python3 tooling/emulator/build_connected_fixture.py --stock
python3 tooling/emulator/guard.py start
PROVISION=yes python3 tooling/emulator/connected_exit.py
python3 tooling/emulator/guard.py stop
```

The opening test samples a no-snapshot AOSP restart. It requires a pixel match to the cover, an intermediate reveal and the previous full page in order, followed by verified locked HOME. Missing a transition frame fails the check. This profile skips the emulator's own boot animation. It tests the app, with no claim about the physical startup sequence.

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

On Linux run haretic/linux/check_partition_images.py with the Android tree, finished target-files ZIP and `--reader` signed input. Keep inspect_boot.py and check_kernel.py beside the script. It compares the saved partition bytes with the built images, checks development-key AVB descriptors and first-stage kernel support, then extracts EROFS as an unprivileged user to verify the packaged APK, services, properties, SystemUI and overlays. On the Mac run haretic/inspect_connected.py on the ZIP with `--expected-apk` pointing to the exact signed reader. The independent release gate is haretic/audit_image.py. An inventory generated from the same ZIP cannot establish release approval.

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

For new incremental Android services work, see the [stage 5 Spaces checkpoint](../haretic/increments/services/CACHE.md). The two Mac layers below recover the older connected build.

The Mac holds two private sets of parts outside Git. The folder names below are relative to the repository. Both RESTORE.txt files assume a fresh, isolated Linux workspace and a non-root build user. The local signing key is separate. Do not upload the repository, account credentials, device backup or signing directory.

| Layer | Parts | Compressed bytes | SHA-256 of SHA256SUMS |
| --- | ---: | ---: | --- |
| .local/do/cold | 103 | 109,831,488,096 | `1a114fea568504f991446fb7fccfe8f86ba865d2615eb13a39ff5a438f73c6a2` |
| .local/do/delta | 5 | 4,330,490,281 | `3bcb2ba77247a1c72fd6b7a0cb6cf8acb7d0d65b25581ef66e50941e4c1f54e8` |

To recover the completed connected build, verify and unpack the baseline first. Before running a build, verify and unpack the delta into the same fresh /work. Skip the source-editing script above when using both archives. It expects the original baseline. The overlay contains the already changed source, signed APK, compiler intermediates, logs and connected target files. It does not remove stale paths. Compare the restored tree with the NUL-separated relative paths in delta/paths.zst and investigate unexpected paths before resuming. Both layers were decompressed locally and the changed files were compared on the builder. A full restore to a new machine and a rebuild there remain untested.

For another incremental check in the restored environment, run `/work/build.sh resume` as builder and `m -j5 check-vintf-all` after lunch in the same environment. Confirm that the ZIP contains the expected signed reader. A full OS build is only needed for framework or system changes. Continue supervised UI testing on prebuilt Haretic with the matching connectedLab signer while the custom system is unvalidated.

## Authenticated USB maintenance build

The next private engineering profile starts from the completed connected checkpoint. On fresh data the default USB function is ADB. The user build keeps Android's authentication and privilege drop. It restores the standard normal-boot adbd APEX and the privileged Shell package. The previous ZIP carried the recovery daemon only. Developer Options stays off by default, the Settings app is absent and the reader's existing kiosk policy is unchanged. Keep the device owner restriction on USB file transfer. A blanket debugging restriction would also prevent this maintenance channel.

Use the Mac's active ADB server keystore path reported by `adb server-status`. A different server home can use another identity even on the same Mac. Supply only the corresponding public .pub file for each authorized host. Keep all public identity files in the private build workspace and the private keys on their originating hosts. The staging tool removes hostname comments, validates the key encodings, sorts them and deduplicates them. Its output is installed as /product/etc/security/adb_keys and is read through Android's existing /adb_keys link. No host account information or device serial is required. A host with its private key can control the device. Use supervised maintenance only.

Run the following as builder from /work/inputs/usb-v1 on the verified connected checkpoint. Repeat the .pub argument for additional computers, with one public key per file. Replacing an embedded key requires a new signed image. Keep the unmodified private checkpoint for future enrollment changes.

```sh
python3 usb_maintenance.py /work/android maintenance.pub
flock -n /work/.sync.lock python3 usb_maintenance.py /work/android maintenance.pub --apply
/work/build.sh resume
```

For verification use `python3 haretic/linux/check_partition_images.py ANDROID_TREE TARGET_FILES --usb --reader SIGNED_APK` on Linux. On the Mac source tooling/env.sh and run `python3 haretic/inspect_usb.py TARGET_FILES --pub HOST.pub` with a separate --pub for each enrolled computer. Also run the connected and independent release checks above. The USB inspector verifies the archive and compiled components. It cannot establish runtime USB operation.

The normal adbd challenge still runs. The framework rejects requests to enroll a new key without opening the SystemUI trust dialog. This policy does not erase previously trusted user keys. Persistent USB state can also override the default on an update. Check existing device state before deployment. There is no configured wireless debugging endpoint. Upstream adbd can fall back to a network listener if USB FunctionFS is absent. Verify listener state on the actual R1, including after restarting without a USB cable.

Before relying on this build, test a fresh offline boot under adult supervision. Check that the intended host gets a non-root shell with no prompt, a never-enrolled host stays unauthorized, no trust dialog appears, and Settings and Developer Options cannot open. Verify HOME, device-owner enrollment and LOCKED task state after restart. Recheck the USB gadget, power-off and recovery path before child use.

### Restore the USB checkpoint

The verified USB delta lives in .local/do/usb/archive. Restore the 103 baseline parts and the five connected parts first, then this five-part USB overlay using its RESTORE.txt. Its SHA256SUMS file has digest `a551c770c4964193cb1d9c3808522aaa0c0ef935596eacf09f5390a0e7089c0e`. The overlay contains 13,466 entries in 4,459,791,549 compressed bytes. It includes the public host identity. Keep the archive private. A restored USB checkpoint already has the product changes, so skip both staging scripts when resuming it. A clean restore and independent rebuild remain untested.

## Managing additional USB computers

The Dec 27 19:41 UTC engineering build includes the `primer-hosts` command. It requires an already authorized USB computer, Android shell UID, MANAGE_DEBUGGING, authenticated ADB, the Primer enrollment policy and wireless debugging off. The Mac identity built into the image remains the recovery host. This code has no wildcard authorization and never shows the Android trust dialog.

From an enrolled computer, source tooling/env.sh with the project ADB server running. Connect just the intended PrimerOS R1. Set SERIAL to its explicitly verified USB serial. Get the new computer's **public** adbkey.pub over a trusted channel. Check the SHA-256 fingerprint with that computer's owner independently. Never copy anyone's private key.

```sh
python3 tooling/device/primer_hosts.py --serial "$SERIAL" list
python3 tooling/device/primer_hosts.py fingerprint /path/to/adbkey.pub
python3 tooling/device/primer_hosts.py --serial "$SERIAL" add /path/to/adbkey.pub --confirm "$VERIFIED_SHA256"
python3 tooling/device/primer_hosts.py --serial "$SERIAL" list
python3 tooling/device/primer_hosts.py --serial "$SERIAL" revoke "$VERIFIED_SHA256" --confirm "$VERIFIED_SHA256"
```

Each enrolled computer has the same maintenance authority, including the ability to enroll another host. Only grant access to trusted administrators. The tool rejects duplicate hosts, unexpected key encodings, ambiguous transports and changes to the built-in key. Revocation asks adbd to disconnect the selected host. Reconnect from a different authorized computer to verify revocation. Treat a lost response as uncertain and list before taking further action.

Additional keys persist in Android's user key store across a normal reboot and follow Android's inactivity expiration policy. A factory reset clears them. A maximum of 32 distinct user keys can be managed through this command. The embedded recovery identity survives the reset. Replacing that embedded identity still requires rebuilding. The feature belongs to the custom OS and is absent on the currently installed Haretic nightly.

### Reproduce the host support patch

Use the USB checkpoint above, working as the unprivileged build user. Stage haretic/hosts/BASE.sha256 and maintenance.patch in /work/inputs/hosts-v1, then under the builder's workspace lock run the following from the Android tree.

```sh
cd frameworks/base/services/core/java/com/android/server/adb
sha256sum -c /work/inputs/hosts-v1/BASE.sha256
patch --dry-run --batch --fuzz=0 -p1 < /work/inputs/hosts-v1/maintenance.patch
patch --batch --fuzz=0 -p1 < /work/inputs/hosts-v1/maintenance.patch
```

Build connectedOs locally, sign with the existing private connected engineering signer and verify with inspect_reader.py. Replace only device/rabbit/r1/primer/PrimerBook.apk with that verified APK. Release keys are unnecessary for this development build. Run the normal incremental build and check-vintf-all. The expected reader SHA-256 for the repaired build is `5463ede63ca9af1063b3a0a3b39d4879f110b62025535aec61a9a9a27d1bcaf6`. Run the partition checks and the USB inspector with `--host-management`. Verify actual key management on a supervised unit before depending on it.

## Wi-Fi setup during installation from a Mac

The private clean installer runs [primer_wifi.py](../tooling/device/primer_wifi.py) twice. It checks the profile and matching Keychain entry before commencing the install. After a successful PrimerOS install and restart it waits up to five minutes for authenticated USB, checks the exact target and build, enables Wi-Fi if necessary and requests one saved connection with auto-join. It expects Android to report both the chosen SSID and validated Wi-Fi Internet. Complete this step before owner enrollment. Simulation, a failed flash and a Haretic restore never run the connection step.

The profile lives at `~/Library/Application Support/PrimerOS/install.json` on the Mac. Use a private directory (0700) and a regular file owned by the current user (0600). This example shows the fields. Replace the placeholders with previously verified digests for the specific unit and build.

```json
{
  "ssid": "Example home network",
  "security": "wpa3",
  "serial_sha256": "<64 lowercase hex characters>",
  "vbmeta_sha256": "<64 lowercase hex characters>"
}
```

Use `wpa2` or `wpa3` for a personal network. The serial digest covers the exact ADB serial without a trailing newline. The build digest covers the signed vbmeta data, excluding partition padding, for this unchained image. Keep these pins when changing the network. Review them before switching targets. A different SSID uses a different Keychain entry.

Run these from the checkout root as needed.

| Command | Purpose |
| --- | --- |
| `python3 tooling/device/primer_wifi.py --set-password` | Enter or replace the selected network's password at the hidden macOS prompt. The service is `org.primer.install.wifi`, keyed by SSID. The Mac's own saved network entry stays unchanged. |
| `python3 tooling/device/primer_wifi.py --check` | Check file permissions, fields and Keychain metadata without accessing a device or reading the password. |
| `python3 tooling/device/primer_wifi.py --apply` | In an approved USB session, retry Wi-Fi only on the already installed system. No firmware change or reset. |

For a supervised incremental build retaining Haretic's upstream USB policy, use `python3 tooling/device/primer_wifi.py --apply-haretic-increment --wait-for-boot` manually. Pin the incremental build's own vbmeta digest in the private profile. This mode requires Haretic `haretic-20261222-1654-nightly`, slot A, orange verified boot state, completed boot with stopped animation, user 0 and authenticated USB shell UID 2000. Both the ADB serial and boot serial must match the profile. The helper checks that the transport and kernel boot ID stay consistent before sending the password. The default `--apply` still requires PrimerOS enrolled-only USB policy.

The credential stays out of the JSON, image, Git, host command line and tool output. The helper supplies it to Android over authenticated USB using standard input. Android receives and saves it. An already validated connection skips the secret lookup. A changed transport during credential access aborts the operation. No password is sent to a device that fails the identity, boot, USB, shell or image checks. A setup failure after flashing returns 20 from the private wrapper. Retry network setup only. The physical device still needs to demonstrate connection and automatic reconnection after reboot.
