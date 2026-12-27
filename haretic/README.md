# PrimerOS on Haretic

This source bundle targets a dedicated R1 product on Haretic's Lineage 24 tree. It contains **no firmware, bootloader, recovery or flashable image**. The upstream Android 17 platform and the AOSP API 36 test emulator are different. The standalone Android 36 resource APKs in `host-checks/` are compiler checks only. Use the source overlays when building Android.

## Reproduce the host checks

From the PrimerOS repository root, with the local Android and Node setup in the project README, run the following.

```sh
make fetch-haretic
make build-haretic
make test-haretic
```

The first target retrieves missing pinned device source and small source excerpts. No firmware or Android platform sync is performed. Later targets run offline against the cached commits and digests. They stage a new device tree from the upstream Git object on each run and apply the patches together. Direct GNU Make declarations, AAPT2 output, isolated Java policy code, APK manifests and synthetic target-files archives are testable here. Soong resolution, ID mapping of overlays against the final targets, SELinux compilation and real services must still be tested on the actual image.

The output is `.local/haretic/PrimerOS-source.zip`. It excludes the lab APK, TEST book, upstream binaries and signing keys. `SHA256SUMS` detects accidental damage. It is not a signature.

## Virtual reader

```sh
make emulator SERIAL=emulator-5596 HEADLESS=yes
make test-home SERIAL=emulator-5596 HEADLESS=yes PROVISION=yes
make test-home SERIAL=emulator-5596 HEADLESS=yes
make stop SERIAL=emulator-5596
```

Use the provisioning option only during adult setup of this named disposable AVD. It installs the test-only, non-debuggable lab APK, establishes device ownership and can acknowledge the exact SystemUI tutorial before the boot test. Policy blocks further installation. Existing owners must match the APK digest. On initial enrollment, a supervised cold boot establishes the live HOME task. A second cold boot requires no assistance. The test verifies the live HOME task and LOCKED state, checks signed fixture pixels at 480×640 and exercises D-pad turns, touch, sleep/wake, Home and Back. It never applies OS patches to the stock emulator.

For an independent negative control, run `make test-home-escape SERIAL=emulator-5596 HEADLESS=yes` after the Home test and before stopping. It fails on a system denial, visible transient bars or a resumed activity mismatch, even after the book regains focus. On the stock image this test is expected to fail. Cold boot the disposable AVD after a stuck denial.

The unsigned appliance input has only a HOME activity and a permission-protected admin receiver. It deliberately shows neutral fallback without a verified session, production trust and reviewed book. The separate lab edition exercises the same reader with TEST-only assets. Neither is a child release. The Home role cannot confer device ownership. A trusted offline parent provisioning and recovery design must be validated before shipping. No silent self-provisioning or permanent debug channel.

## Integrate on a Linux builder

Use a clean, authorized Android checkout with the manifest commit in `sources.json`. Put `primer.xml` in the checkout's `.repo/local_manifests/` before a separately authorized sync. The manifest is a partial source lock. Resolve remaining upstream branches to immutable revisions and retain the entire resolved manifest before comparison. The firmware project is deliberately excluded. The bundle has no network installer.

From a clean tree with all dependencies present, set `BUNDLE` to the absolute path of the unpacked source bundle. Confirm its trusted digest and verify the checksums. Review changes and use only a dedicated disposable source checkout.

```sh
(cd "$BUNDLE" && sha256sum -c SHA256SUMS)
python3 "$BUNDLE/preflight.py" .
git -C device/rabbit/r1 apply "$BUNDLE/device.patch"
git -C build/make apply "$BUNDLE/platform.patch"
git -C frameworks/base apply "$BUNDLE/framework/primer.patch"
git -C frameworks/base apply "$BUNDLE/immersive/primer-immersive.patch"
git -C frameworks/base apply "$BUNDLE/power/primer-power.patch"
git -C frameworks/base apply "$BUNDLE/watchdog/heartbeat.patch"
cp "$BUNDLE/watchdog/PrimerWatchdog.java" "$BUNDLE/watchdog/RebootGuard.java" frameworks/base/services/core/java/com/android/server/wm/
cp "$BUNDLE/PrimerBook.apk" device/rabbit/r1/primer/PrimerBook.apk
```

Keep the product identifier `haretic_r1` for the upstream Health product and SOC checks. Use the checked-out tree's release configuration, user variant only. Build target files with the Android build system. Never substitute a mock Health selector, skip integrity checks, reuse a generic image, or run Haretic's device installer. The default development certificate allows local build experiments only. Require dedicated release certificates and owner-controlled trust before release.

The device patch keeps boot layout, watchdog, panel, charging, thermal, battery Health, input layouts, deep suspend configuration and PowerVR integration. It removes the upstream hashtree-disable flag and selects the book, three overlays and required platform services. No wheel daemon or socket is needed. OCH1970 key events map directly to DPAD_UP and DPAD_DOWN. Use the upstream Wi-Fi, Bluetooth, mainline audio, UCM, amplifier, sensors, camera and Codec2 integrations. Keep platform connectivity and media services. Exclude the optional modem and GNSS products and their two device-node imports. Keep upstream kernel module selection except the diagnostic modem probe. A build-time inventory checks radio and audio dependencies including crc8 for the amplifier. A module's presence never establishes runtime behavior.

V1 has no permission to reach a network, capture audio or access the camera. Upstream powers the Wi-Fi interface at boot. Radio power, calibration failure, vendor logging and platform traffic need separate tests. A future signed B2 update needs authenticated parent controls, explicit consent for live audio and short-lived provider access without a stored provider secret. Test pairing, permission prompts, headset buttons and network loss before enabling it.

## Startup and recovery

Android owns persistent HOME and normal crash recovery. The app uses the existing lock-task and device-owner APIs. The system-side monitor calls [Android's main-thread ping](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/core/java/android/app/ActivityThread.java) for the focused owner HOME on the default display while locked and awake. It invalidates old replies on task, process, owner or sleep changes. It uses no receiver, network or wake lock.

The default interval is 10 seconds with 12 seconds to answer. A missed reply first requests termination of the book process so Android can restore HOME. After a 60-second backoff another failed ping can request a normal system reboot. A persistent exclusive marker limits this to one attempt until ten minutes of healthy replies. Storage failure suppresses reboot. These are initial policy choices. JDK tests use fake Android services with a real temporary directory. The full system still needs a cold-start freeze, crash loop, real reboot, low battery, shutdown, keyguard and emergency interruption tests. A responding main thread cannot prove that pixels or streaming audio are progressing. A crash before a focused locked HOME exists is outside this monitor.

The framework patches preserve denied launches as denials, suppress the first-use tutorial and status-bar swipes during a verified immersive locked book session, and restrict the power menu for this product. Verify effective user settings, power policy, shade, assistant, accessibility, keyguard, USB, low battery, emergency and crash behavior on the complete system. Test availability of real power-off and required emergency functions. A button in an overlay proves neither.

## Remaining gates

The build needs verified device-specific kernel, modules, DTB table and DTBO, generated Health inputs, matching PowerVR, radio, amplifier and MediaTek codec inputs and reviewed firmware. The stand-alone ARM64 experiment produced a raw device tree, without the Android DTB table or DTBO. The stock restore route for the observed R1 remains unverified. No permission to change hardware follows from a passing build. No hardware action is part of these steps.

Run `python3 audit_image.py TARGET_FILES.zip --allow-apps REVIEWED_PATHS.txt` with independently approved, exact APK and APEX paths, one per line. Do not derive the allowlist by blindly accepting the image. The tool checks names, properties, certificate metadata and AVB headers. It cannot inspect nested module contents, verify signatures or establish boot safety. Separately inspect actual signing chains, loaded policy, HOME resolution, SELinux enforcement, provisioning and rollback. The repository's STATUS, RECOVERY and HARDWARE_SESSION documents govern physical work.
