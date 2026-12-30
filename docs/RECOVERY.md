# Recovery for the supervised R1

The [verified configuration](HARDWARE_SESSION.md#stage-5-linked-side-button-update) is 1750-primerlink with voiceLab. Preserve the current APK and archive. Keep the [1800 forward return](../haretic/increments/voice/RETURN.md) separately verified and available. Its host rehearsal passed. Physical return remains untested.

- **Reader failure.** Check the running firmware, owner, lock, package signer and archive before changing the APK. The current reader supports both relays. Older readers may misread the sheet archive.
- **Firmware return.** The stock updater requires a newer version. The 1800 package restores the stage 4 filesystem and keeps the installed reader. Recheck the [installation prerequisites](INSTALL_VALIDATION.md) and supervise the whole update. Release the second press before eight seconds on stage 4.
- **Interrupted write or missing installer access.** Stop. A forward return cannot repair failed loader access. Preserve the log and identify the last confirmed partition operation before considering recovery. Do not repeat a write blindly, switch slots or relock.
- **Stock rabbitOS.** The private same-unit backup predates Haretic and excludes personal userdata. It is not a verified downgrade or relock path. The official stock flash and fastboot export routes remain unverified. A clean reinstall can erase user data.

The [stock installer rehearsal](../haretic/increments/voice/RETURN.md#file-backed-update-rehearsal) uses synthetic storage. It cannot establish physical recovery, retention of real data or behavior after power loss.
