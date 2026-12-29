# PrimerOS on Haretic

**Hardware deployment blocked.** The 012447 development image failed first boot. Read the [kernel and verified partition comparison](../docs/INSTALL_VALIDATION.md). Use the prebuilt Haretic nightly for supervised app development.

Start with [following Haretic](UPSTREAM.md) for the connected build, upstream checks and source replay. See [the connected OS engineering build](../docs/CONNECTED_OS.md) for the current reader and AVD tests. The separate manual patch sequence below builds the offline baseline.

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

## Primer artwork

**On the supervised R1**, the [incremental build](increments/README.md) retains the original Haretic splash and kernel. The [recorded restart](../docs/BOOT_REVIEW.md) showed rabbit/R1 branding before the Android fox and a cropped app icon before the book. The Primer-only startup goal remains open.

The root `Primer-Icon.png` supplies the regular and round adaptive icon in all Android variants. Gradle copies it into generated resources. `make test-haretic` follows the compiled manifest and drawable references and compares decoded pixels with the original. The stage 3 Android movie uses `bootanimation.zip` for both themes. The separate offline splash tool uses the first frame. The shutdown archive uses the last frame, which must exactly match `Primer-Boot.png`.

To reproduce both boot formats offline, use an empty output directory and the unmodified logo file from the pinned Haretic nightly. Skip the last command if the private nightly is unavailable.

```sh
mkdir -p .local/primer-art
python3 haretic/branding/boot.py .local/primer-art
python3 haretic/branding/early.py "$ORIGINAL_LOGO" .local/primer-art/primer.rgb .local/primer-art/primer-logo.bin
```

The early splash tool checks the original digest and refuses to overwrite existing output. It replaces frame zero and preserves all 59 remaining compressed streams. This separate file does not enter Android target-files. The existing restricted installer protects the entire logo partition. Neither this tool nor the source bundle changes a device. Kernel logo suppression and display transitions still require observation on hardware.

## Virtual reader

```sh
make emulator SERIAL=emulator-5596 HEADLESS=yes
make test-home SERIAL=emulator-5596 HEADLESS=yes PROVISION=yes
make test-home SERIAL=emulator-5596 HEADLESS=yes
make stop SERIAL=emulator-5596
```

Use the provisioning option only during adult setup of this named disposable AVD. It installs the test-only, non-debuggable lab APK, establishes device ownership and can acknowledge the exact SystemUI tutorial before the boot test. Policy blocks further installation. Existing owners must match the APK digest. On initial enrollment, a supervised cold boot establishes the live HOME task. A second cold boot requires no assistance. The test verifies the live HOME task and LOCKED state, checks signed fixture pixels at 480×640 and exercises wheel-equivalent up/down turns, touch and short power-button presses for sleep and wake. It never applies OS patches to the stock emulator.

For touchscreen edge and corner gestures, run `make test-home-escape SERIAL=emulator-5596 HEADLESS=yes` after the Home test and before stopping. It fails on an unknown overlay, persistent change or a loss of lock or focus. The API 37 control permits the reviewed transient status strip when it clears automatically. See the [stock Haretic assessment](../docs/STOCK_HARETIC.md) for the API 37 control.

The unsigned appliance input has only a HOME activity and a permission-protected admin receiver. It deliberately shows neutral fallback without a verified session, production trust and reviewed book. The separate lab edition exercises the same reader with TEST-only assets. Neither is a child release. The Home role cannot confer device ownership. A trusted offline parent provisioning and recovery design must be validated before shipping. No silent self-provisioning or permanent debug channel.

## Integrate on a Linux builder

Use a clean, authorized Android checkout with the manifest commit in `sources.json`. Put `primer.xml` in the checkout's `.repo/local_manifests/` before a separately authorized sync. The manifest is a partial source lock. Resolve remaining upstream branches to immutable revisions and retain the entire resolved manifest before comparison. The firmware project is deliberately outside the default manifest. An authorized private Linux build also needs a separate local manifest with the exact project below. The bundle includes no network installer.

```xml
<manifest>
  <project name="LineageOS/android_external_linux-firmware-mainline" path="external/linux-firmware-mainline" revision="dbcbcf3f199516846bb6a7f18771e4bef28f06ce" upstream="refs/heads/lineage-24.0" />
</manifest>
```

### Reuse the matching hardware stack

For private engineering only, use the non-root, Google-free [Haretic nightly](https://github.com/haretic/release/releases/tag/haretic-20261222-1654-nightly) identified by asset name and SHA-256 in `sources.json`. Keep the archive and outputs outside source control. A checksum establishes file identity only. Distribution rights, device compatibility and a stock rollback route remain unverified.

On x86-64 Linux use an unprivileged account, a fresh scratch directory name, Python 3.10+, GNU tar, xz, simg2img and fsck.erofs. Run from the Android checkout before the integration below, with BUNDLE and ARCHIVE set to absolute paths and WORK set to a new, private path **outside** Android.

```sh
(cd "$BUNDLE" && sha256sum -c SHA256SUMS)
bash "$BUNDLE/linux/prepare_release.sh" "$ARCHIVE" "$WORK" "$PWD"
```

The helper verifies the archive before extracting only the release manifest, boot, DTBO and super. It checks the LP metadata and backup, reads only vendor_a from the raw super file, and unpacks EROFS without mounting it. It keeps the matching kernel, DT table, DTBO and 13 modules. The embedded config supplies Health flags. It never adopts the release ramdisk, bootloader, vbmeta or applications. The PowerVR build rules are reconstructed from the verified vendor files and HAL declarations. They still require link, graphics and suspend tests. The 113-entry inventory covers generated rules and imported material. Any mismatch stops integration. Treat an interrupted staging directory as incomplete and retry in a fresh checkout.

The independent kernel cross-compile is diagnostic only. Its raw tree disables non-removable MMC at 0x11230000 while the release enables it. Its GCC 11 config also lacks the GCC 13 release build's automatic zero initialization of stack variables. Keep that experiment separate from the release modules and selected build inputs.

### Apply the offline edition

From a clean tree with all dependencies present, set `BUNDLE` to the absolute path of the unpacked source bundle. Confirm its trusted digest and verify the checksums. Review changes and use only a dedicated disposable source checkout.

```sh
(cd "$BUNDLE" && sha256sum -c SHA256SUMS)
python3 "$BUNDLE/preflight.py" .
git -C device/rabbit/r1 apply "$BUNDLE/device.patch"
git -C build/make apply "$BUNDLE/platform.patch"
git -C frameworks/base apply "$BUNDLE/framework/primer.patch"
git -C frameworks/base apply "$BUNDLE/framework/hardware-face.patch"
git -C frameworks/base apply "$BUNDLE/immersive/primer-immersive.patch"
git -C frameworks/base apply "$BUNDLE/power/primer-power.patch"
git -C frameworks/base apply "$BUNDLE/watchdog/heartbeat.patch"
cp "$BUNDLE/watchdog/PrimerWatchdog.java" "$BUNDLE/watchdog/RebootGuard.java" frameworks/base/services/core/java/com/android/server/wm/
cp "$BUNDLE/bootanimation.zip" device/rabbit/r1/primer/bootanimation.zip
cp "$BUNDLE/shutdownanimation.zip" device/rabbit/r1/primer/shutdownanimation.zip
cp "$BUNDLE/PrimerBook.apk" device/rabbit/r1/primer/PrimerBook.apk
```

Use the pinned tree's product-selection function to avoid Lineage's automatic roomservice downloads. The Android 17 source tree has two Protobuf 21.12 vendor compatibility providers. Use Lineage's product scan exclusion for the ARM-only duplicate. Exclude the optional VPN and app folders as well. Set LINEAGE_BUILD explicitly because check_product clears the variant for its probe, which would trip the user-only guard. Select the supported Ninja backend. Siso failed to load its generated main.star with an absolute out directory on our Linux host.

```sh
export LINEAGE_BUILD=r1 SOONG_NINJA=ninja GOMAXPROCS=6 GOMEMLIMIT=20GiB
source build/envsetup.sh
_lunch_meat haretic_r1 cp2a user && m -j5 target-files-package
```

Keep the product identifier `haretic_r1` for the upstream Health product and SOC checks. Use the checked-out tree's release configuration, user variant only. Build target files with the Android build system. Never substitute a mock Health selector, skip integrity checks, reuse a generic image, or run Haretic's device installer. The default development certificate allows local build experiments only. Require dedicated release certificates and owner-controlled trust before release.

The device patch keeps boot layout, watchdog, panel, charging, thermal, battery Health, input layouts, deep suspend configuration and PowerVR integration. It removes the upstream hashtree-disable flag and selects the book, three overlays and required platform services. No wheel daemon or socket is needed. OCH1970 key events map directly to DPAD_UP and DPAD_DOWN. Use the upstream Wi-Fi, Bluetooth, mainline audio, UCM, amplifier, sensors, camera and Codec2 integrations. Keep platform connectivity and media services. Exclude the optional modem and GNSS products and their two device-node imports. Keep upstream kernel module selection except the diagnostic modem probe. A build-time inventory checks radio and audio dependencies including crc8 for the amplifier. A module's presence never establishes runtime behavior.

V1 has no permission to reach a network, capture audio or access the camera. Upstream powers the Wi-Fi interface at boot. Radio power, calibration failure, vendor logging and platform traffic need separate tests. A future signed B2 update needs authenticated parent controls, explicit consent for live audio and short-lived provider access without a stored provider secret. Test pairing, permission prompts, headset buttons and network loss before enabling it.

## Startup and recovery

Android owns persistent HOME and normal crash recovery. The app uses the existing lock-task and device-owner APIs. The system-side monitor calls [Android's main-thread ping](https://github.com/haretic/android_frameworks_base/blob/deae936a3562542ec9cdba9b676e2d9b4d480539/core/java/android/app/ActivityThread.java) for the focused owner HOME on the default display while locked and awake. It invalidates old replies on task, process, owner or sleep changes. It uses no receiver, network or wake lock.

The default interval is 10 seconds with 12 seconds to answer. A missed reply first requests termination of the book process so Android can restore HOME. After a 60-second backoff another failed ping can request a normal system reboot. A persistent exclusive marker limits this to one attempt until ten minutes of healthy replies. Storage failure suppresses reboot. These are initial policy choices. JDK tests use fake Android services with a real temporary directory. The full system still needs a cold-start freeze, crash loop, real reboot, low battery, shutdown, keyguard and emergency interruption tests. A responding main thread cannot prove that pixels or streaming audio are progressing. A crash before a focused locked HOME exists is outside this monitor.

The framework patches preserve denied launches as denials, suppress the first-use tutorial and status-bar swipes during a verified immersive locked book session, and restrict the power menu for this product. Verify effective user settings, power policy, shade, assistant, accessibility, keyguard, USB, low battery, emergency and crash behavior on the complete system. Test availability of real power-off and required emergency functions. A button in an overlay proves neither.

## Remaining gates

Matching hardware inputs can now be staged privately. The build still needs runtime validation, a reviewed update path, independent release signing, authorized content and safe provisioning. The stock restore route for the observed R1 remains unverified. No permission to change hardware follows from a passing build. No hardware action is part of these steps.

Run `python3 audit_image.py TARGET_FILES.zip --allow-apps REVIEWED_PATHS.txt` with independently approved, exact APK and APEX paths, one per line. Do not derive the allowlist by blindly accepting the image. The tool checks names, properties, certificate metadata and AVB headers. It cannot inspect nested module contents, verify signatures or establish boot safety. Separately inspect actual signing chains, loaded policy, HOME resolution, SELinux enforcement, provisioning and rollback. The repository's STATUS, RECOVERY and HARDWARE_SESSION documents govern physical work.

### Optional side-button delivery

The local product sets `ro.primer.side_click=true` and uses a wake-only single press. The power patch forwards individual short presses to the focused Primer package with down/up uptime in milliseconds. Android handles wake and [continuous ten-second shutdown](../docs/CONNECTED_OS.md#hold-the-side-button-for-10-seconds-to-shut-down) separately. The connected reader handles triple clicks. The bundled offline appliance has no receiver. Building the OS bundle alone does not enable story reset.

The existing nightly lacks this relay. For a supervised diagnostic on the pinned nightly only, see `tooling/device/primer-side.sh`. It requires an independently verified USB transport, installed connectedLab digest, test owner, locked task and focused reader. The foreground shell helper reads the system server’s `intercept_power` events for up to five minutes and leaves no startup service. Use `--observe` first to record short-press timestamps without sending events to the app. The existing nightly needs a relay for the gesture. Closing the shell ends the diagnostic.
