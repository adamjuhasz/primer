# R1 installation checks

Check the [hardware record](HARDWARE_SESSION.md) for the running pair. For 0410 use the [stage 7 package and recovery pins](../haretic/increments/voice/STAGE7.md#build-record) and verify the 0420 return. The [0200 session](HARDWARE_SESSION.md#stage-6-configurable-side-button-update) and [0210 return](../haretic/increments/voice/STAGE6.md#0200-build--2026-12-30-utc) describe the previous update. The running Android version property still names the nightly. Verify the boot metadata and all four active roots.

Before any write, verify the exact unit and storage identity, active slot A, unlocked state, both loaders, current metadata and partition roots, retained data, battery, stable power, pinned installer and both archives. Check the receipt ledger and recovery path. Stop on ambiguity, a mismatch, a failed read or uncertain write. Never reuse an apply marker or assume a second bootable slot. The update preserves userdata, metadata and md_udc but rewrites both LK copies. Do not disconnect during writes.

## Why the integrated image is quarantined

**Do not install PrimerOS 012447.** The stock Haretic 1.0.1 CLI completed a clean install of `haretic-20261228-0124-primerdev-r1_bvN.tar.xz` (SHA-256 `2524f7ae6fe1a928c42738d10e1dfd8831d7c8f8f9e2cfe5c473f4a71bf9a6bf`). The owner saw the Haretic splash repeatedly. macOS saw preloader connections about ten seconds apart. No Android debugging interface appeared. The earlier seven-partition wrapper was absent from this run.

### What the checks missed

The preflight compared the installer write sequence, archive hashes and simulated restoration. The builder verified signatures, checked file contents and required Primer's desired AVB flags. The emulator ran the app on an AOSP system. None exercised the shipped kernel mounting these images. The earlier validation left runtime hashtree enforcement open. That gap should have blocked deployment.

The first fork patch (74787ed) changed the verified boot policy. It also dropped Haretic's installed-version properties, explaining the missing version in the installer's follow-up check. The board test required the policy change without checking kernel support. The [stock installer](https://github.com/haretic/installer/blob/c2789ca83119308fe85ca81d7c760f3f9dc59316/haretic_installer/flow.py#L422-L478) verifies writes and requests a restart. Its completion status covers storage only.

| First-stage input | Haretic 20261222-1654 bvN | PrimerOS 012447 |
| --- | --- | --- |
| Kernel, device tree, DTBO, LK and early splash | Reference | Byte-identical |
| First-stage fstab | Four logical AVB mounts | Byte-identical |
| Boot ramdisk | Reference | Changed |
| Top-level vbmeta flags | 1, hashtrees inactive | 0, hashtrees active |
| Error correction in hashtree descriptors | All four | All four |
| Kernel configuration | DM_VERITY built in, DM_VERITY_FEC absent | Same |

The shared compressed kernel SHA-256 is `d7c3b2b7c2503f0566fec888f72cf381c4a23719b03a25eac62306ec56268831`. Primer's FEC sizes in bytes are 5,382,144 for system, 860,160 for system_ext, 114,688 for product and 1,245,184 for vendor. [Android's pinned filesystem manager](https://github.com/LineageOS/android_system_fs_fs_mgr/blob/b1dd5c6ccee0aa3019020925204ed72942a822be/libfs_avb/avb_util.cpp#L73-L77) requests forward error correction when the size is positive. The ramdisk's libfs_mgr contains the request string. The kernel config lacks that capability and the kernel has no corresponding option string. The [R1 kernel source](https://github.com/haretic/android-kernel-mt6765-rabbitr1/blob/e42080cd962bd07dab4475663e35740c281505d6/drivers/md/dm-verity-fec.h#L104-L147) shows how a build without FEC rejects those options. [First-stage init](https://github.com/haretic/android_system_core/blob/122fddc5d205799cd46202f735eaaea692b7a100/init/first_stage_init.cpp#L551-L553) treats required mount failure as fatal.

**Confirmed on the R1 after USB setup.** The recovered Android SYSTEM_LAST_KMSG contains the same system root digest, salt and 164,681 data blocks as 012447. At 2.255 s init reported successful AVB loading and requested nine feature arguments including the eight forward-error-correction arguments. The kernel rejected the number of feature arguments with EINVAL. Init failed to mount /system and issued InitFatalReboot at 2.258 s. The failure preceded the Android framework and the reader. The earlier USB read error occurred in a different session before a write and remains unexplained.

### Prevention

The Linux partition check and the two offline rehearsals now compare the exact kernel configuration with required hashtree features. The three pinned Primer packages fail this check. Leave the installer unchanged. Use the [verified Haretic increments](../haretic/increments/README.md) with the separately installed reader. Any future fork needs an independently validated matching kernel and image policy, a reproducible baseline and a way to collect early boot failures. Change one subsystem at a time. A host pass alone cannot qualify a build for use.
