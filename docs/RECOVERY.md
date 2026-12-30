# Recovery for the supervised R1

The [verified configuration](HARDWARE_SESSION.md#stage-7-gesture-policy-update) is 0410-primergesture with voiceLab. Preserve the current APK and archive. Keep the [0420 forward return](../haretic/increments/voice/STAGE7.md#build-record) separately verified and available. Its host rehearsal passed. Physical return remains untested.

- **Unexpected button behavior.** With the reader awake, run `show` using the [V4 policy tool](../tooling/device/GESTURE_POLICY.md). If the stored and active policies agree, save the current configuration before using `reset` to restore all 17 defaults. A policy change requires no reboot. Stop if the two values disagree.
- **Reader failure.** Check the running firmware, owner, lock, package signer and archive before changing the APK. The current reader supports V4, V3, V2 and the older classified relay. A V3-only reader cannot handle V4 events. Older readers may misread the sheet archive.
- **Firmware return.** The stock updater requires a newer version. The 0420 package restores the stage 6 filesystems and keeps the installed reader. The older 0210 return cannot update 0410. Recheck the [installation prerequisites](INSTALL_VALIDATION.md) and supervise the whole update. After returning to V3, check the [V3 preset](../tooling/device/BUTTON_LAYOUT.md). V3 ignores the V4 policy and uses its own stored value or the hold-to-talk default.
- **Interrupted write or missing installer access.** Stop. A forward return cannot repair failed loader access. Preserve the log and identify the last confirmed partition operation before considering recovery. Do not repeat a write blindly, switch slots or relock.
- **Stock rabbitOS.** The private same-unit backup predates Haretic and excludes personal userdata. It is not a verified downgrade or relock path. The official stock flash and fastboot export routes remain unverified. A clean reinstall can erase user data.

The [stock installer rehearsal](../haretic/increments/voice/STAGE7.md#build-and-verify) uses synthetic storage. It cannot establish physical recovery, retention of real data or behavior after power loss.
