# Recovery for the supervised R1

The [verified configuration](HARDWARE_SESSION.md#stage-6-configurable-side-button-update) is 0200-primerhold with voiceLab. Preserve the current APK and archive. Keep the [0210 forward return](../haretic/increments/voice/STAGE6.md#0200-build--2026-12-30-utc) separately verified and available. Its host rehearsal passed. Physical return remains untested.

- **Unexpected hold behavior.** Check the [active preset](../tooling/device/BUTTON_LAYOUT.md) with the reader awake. Use `reset` to restore hold-to-talk on V3. A change of preset requires no firmware update.
- **Reader failure.** Check the running firmware, owner, lock, package signer and archive before changing the APK. The current reader supports V3, V2 and the older classified relay. Older readers may misread the sheet archive.
- **Firmware return.** The stock updater requires a newer version. The 0210 package restores the stage 5 filesystems and keeps the installed reader. The older 1800 return cannot update 0200. Recheck the [installation prerequisites](INSTALL_VALIDATION.md) and supervise the whole update. After a return to V2, a single ten-second hold powers off. Click and hold the second press to speak.
- **Interrupted write or missing installer access.** Stop. A forward return cannot repair failed loader access. Preserve the log and identify the last confirmed partition operation before considering recovery. Do not repeat a write blindly, switch slots or relock.
- **Stock rabbitOS.** The private same-unit backup predates Haretic and excludes personal userdata. It is not a verified downgrade or relock path. The official stock flash and fastboot export routes remain unverified. A clean reinstall can erase user data.

The [stock installer rehearsal](../haretic/increments/voice/STAGE6.md#rebuild-and-review) uses synthetic storage. It cannot establish physical recovery, retention of real data or behavior after power loss.
