# Firmware review · 26 December 2026

Both paths remain BLOCKED. The [source inventory](source-manifest.json) pins independent GitHub heads and hashes the reviewed text. It does not establish a reproducible build. No firmware, installer or vendor binaries were downloaded. Recheck all revisions before any later session.

## Vendor kernel and AOSP GSI

Start with stock measurements. The [R1 kernel branch](https://github.com/rabbit-hmi-oss/android_kernel_rabbit_mt6765/tree/8167c8c1087f057d2ef302fc93b47554291687ec) offers a way to retain vendor power, input and charging support. Check the observed build against source and patch history. A [Google AOSP GSI](https://developer.android.com/topic/generic-system-image/) is a compatibility experiment only. Verify Treble, ABI, vendor API/VNDK, HALs, partition capacity and AVB before selecting a version. R1 support remains unknown. Inspect vendor services, radio traffic, proprietary blob provenance and security updates. Test wheel mapping, wake, charge and thermal behavior separately.

## Haretic

[Upstream](https://github.com/haretic) describes Android 17, LineageOS 24 and Linux 7.3.x with custom input and display support. The maintainer calls out uncertain power performance and an optional rooted image. Reject rooted variants. The [device configuration](https://github.com/haretic/android_device_rabbit_r1/blob/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506/device.mk) includes WebDesk, USB emulation, tunnel packages and debug recovery ADB key support. Audit actual listeners and remove unnecessary services before testing. The [board config](https://github.com/haretic/android_device_rabbit_r1/blob/7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506/BoardConfig.mk) sets AVB flags that disable hashtree verification. Require review of the entire verified boot chain, recovery, kernel patches, vendor dependencies and SELinux enforcement. A current tree does not establish the security of a shipped binary.

For either path, reject an unauthenticated root shell, open listener, debug keys, permissive SELinux or broken power protection. Require production user builds and a separate owner-controlled maintenance path. Record exact manifest, blob licenses and hashes on a supported Linux builder before any proposed build. [AOSP prerequisites](https://source.android.com/docs/setup/start/requirements)
