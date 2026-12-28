# R1 installation and rollback validation

## Failed first boot · 2026-12-28 UTC

**Do not install PrimerOS 012447.** The stock Haretic 1.0.1 CLI completed a clean install of `haretic-20261228-0124-primerdev-r1_bvN.tar.xz` (SHA-256 `2524f7ae6fe1a928c42738d10e1dfd8831d7c8f8f9e2cfe5c473f4a71bf9a6bf`). The owner saw the Haretic splash repeatedly. macOS saw preloader connections about ten seconds apart. No Android debugging interface appeared. The earlier seven-partition wrapper was absent from this run.

### What the checks missed

The preflight compared the installer write sequence, archive hashes and simulated restoration. The builder verified signatures, checked file contents and required Primer's desired AVB flags. The emulator ran the app on an AOSP system. None exercised the shipped kernel mounting these images. The earlier validation below explicitly left runtime hashtree enforcement open. That gap should have blocked deployment.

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

The Linux partition check and the two offline rehearsals now compare the exact kernel configuration with required hashtree features. The three pinned Primer packages fail this check. Leave the installer unchanged. Keep the official system and test the reader on top of it. Any future fork needs an independently validated matching kernel and image policy, a reproducible baseline and a way to collect early boot failures. Change one subsystem at a time. A host pass alone cannot qualify a build for use.

### Stock recovery

The same unmodified installer wrote the original Haretic nightly, verified the writes and requested restart at 02:41:57 UTC. One preloader connection followed. The same unit appeared as rabbit r1 after 104 seconds and then as haretic_r1 on USB transport 174. This is strong evidence against a persistent USB fault causing the earlier repeatable loop. Recovery was a clean install and erased the previous app and settings.

The owner confirmed the Haretic home or setup screen. No further preloader reset appeared through 02:46:19 UTC. ADB listed the device but shell queries returned `error: closed`. After the owner completed setup and authorized the Mac, transport 175 confirmed boot completion, the exact stock digest and the prior kernel error above. See the [incremental plan](../haretic/increments/README.md).

## Haretic clean-install comparison · 2026-12-28 UTC

The failed PrimerOS package used Haretic 1.0.1's package builder and unchanged clean-install flow. The older seven-partition wrapper and its extra comparison steps are historical experiments. Keep them out of the current install workflow.

These offline checks on the Mac with the pinned private inputs now stop at the mount compatibility check. Neither command opens USB.

```sh
python3 tooling/device/check_clean_install.py --stock-splash
python3 tooling/device/rehearse_interruption.py --stock-splash
```

On matching simulated slot A layouts the official bvN nightly and PrimerOS have identical write order and cover 22 partitions. Only the sparse super byte count differs. Haretic writes both LK payloads while retaining the existing trailing bytes in each LK partition. It writes the packaged logo and erases user data. The PrimerOS package contains the original Haretic LK and logo bytes. There is no special skip for them.

This is a simulation. Restoring a temporary file snapshot cannot establish physical recovery. No hardware operation or approval is implied.

## Historical checks · 2026-12-27 UTC

**Flash blocked.** The supported update path cannot authenticate this build. The available restore archive predates Haretic and would write a locked security configuration. The physical R1 remained in its running OS throughout this check. No device writes, mode changes, live restore or USB download-agent session took place.

## Inputs and scope

- REAL_R1, guarded USB reads on Haretic 20261222-1654 nightly, Android 17, user 0. Battery 95%, USB powered, 32.5 °C at initial check. Slot A, unlocked, boot complete, A/B with no virtual A/B. Haretic is the current working system. Primer is the device owner, HOME resolves to Primer, and lock task is LOCKED.
- The live boot vbmeta digest matched the first 5,120 bytes of the [matching Haretic release](https://github.com/haretic/release/releases/tag/haretic-20261222-1654-nightly) vbmeta image, consistent with the reported size. This check does not cover every partition.
- HOST candidate `.local/do/hosts/build-20261227-194123-target_files.zip`, SHA-256 `0126971432937981e8c35e3509c58e62d05315c1d2d2e2b0ba25ed4c34514149`. Development keys. The kernel, boot command line and embedded device tree match the bvN archive byte for byte. Ramdisk and vbmeta differ. The first 44,528 bytes of DTBO match, but the complete padded images differ. The A/B target list excludes DTBO and includes boot, product, system, system_ext, vbmeta and vendor.
- Read-only retrieval of both live logical partition maps succeeded. Boot-control queries did not establish slot retry counters or a successful-boot flag. No privileged access was attempted.

## Installation checks

| Check | Result |
| --- | --- |
| Live storage | Both metadata views have the same extents. The four B logical partitions have no allocated blocks. B cannot currently boot an independent copy of Android. |
| Linux host layout rehearsal | PASS for space only. Used the builder's lpmake with 8,792,064,000 bytes, 65,536-byte metadata, 3 metadata slots, and two 4 GiB groups. Compared all eight simulated extents with the captured A offsets and candidate sizes. A offsets and lengths remained exact. B's 922,046,464 bytes fit without overlap. The temporary metadata file was deleted. |
| Haretic 1.0.1 package parser | Rejected the exact PrimerOS build as expected. Target-files is an Android build intermediate. It lacks the Haretic installer manifest and full sparse super image, and has no OTA payload. |
| [Android A/B update](https://source.android.com/docs/core/ota/ab) | The active update engine uses the system OTA trust store. SHA-256 of the sole DER SubjectPublicKeyInfo is `7c2ab2324da0fda156f1b0ee840ebe1c2847aef9d75638eb421964752a72c8b0`. The development system and boot ramdisk each trust only `ef57b690165cb561b5026922c00d2d6574e8b184fa7d161e076f06e06e6d35db`. An OTA signed with our development key would lack a trusted signature. No OTA was submitted. |
| Shared Android data | apksigner verified framework-res and SystemUI with certificate SHA-256 prefix `189e062bee59968c49` live and `c8a2e9bccf597c2fb6` in the candidate. Primer also changes signer from `471068a648f9` to `63397b19d522`. No compatible signing lineage or device-owner migration is verified. Preserving slot A alone cannot guarantee preservation of shared data. |

## Recovery rehearsal

Ran `python3 -I -u tooling/device/rehearse_recovery.py` with Python 3.14 on Apple Silicon, exit 0. The [host harness](../tooling/device/rehearse_recovery.py) loads four hash-pinned modules from [installer 1.0.1](https://github.com/haretic/installer/tree/c2789ca83119308fe85ca81d7c760f3f9dc59316/haretic_installer). The USB driver is replaced with a constants-only stub and exception type. A memory buffer returns the last simulated write for immediate readback. Firmware copy sources and LK padding are synthetic. The real source GPT and archive provide offsets and input data. The harness neither persists a disk image nor runs a boot.

Local prerequisites are the pinned stable-flow.py, stable-package.py and stable-r1.py under .local/install-review, sparse.py under .local/do/rollout, the pinned target ZIP above, the nightly bvN archive and its verified extracted sibling under .local/install-review/mac-1.0.1, and exactly one private installer backup in the Mac's Application Support directory. Keep these inputs outside Git.

| HOST exercise | Observed |
| --- | --- |
| Original backup | Independent session log and backup identity comparison passed. Checksums, inventory, restore order, GPT and 50 decompressed image hashes passed. |
| [Restore](https://github.com/haretic/installer/blob/c2789ca83119308fe85ca81d7c760f3f9dc59316/haretic_installer/flow.py#L481-L511) | Simulated 9,456,164,864 bytes across 38 writable partitions. Order, byte counts and hashes matched. Final writes were boot_a, boot_b and para. Both preloaders, GPTs and protected identity/calibration partitions were excluded. |
| Wrong identity or wrong boot partition size | Both refused before any simulated write. |
| Matching Haretic package | Verified the pinned archive and six unpacked image hashes. A deliberately corrupted first readback stopped the update at super. |
| [Haretic update](https://github.com/haretic/installer/blob/c2789ca83119308fe85ca81d7c760f3f9dc59316/haretic_installer/flow.py#L391-L475) | Simulated 2,498,475,949 bytes in 16 partitions, including **both LK bootloader copies**, shared super, boot_a and the boot record. No independent preservation of A. |
| Haretic clean install | Simulated 2,706,726,829 bytes in 22 partitions. Also clears metadata and the first 64 MiB of userdata, putting encrypted data at risk of permanent loss. |

The backup records an earlier locked rabbitOS installation. The saved seccfg parses as **locked** and the saved boot control record has a valid checksum and selects A. Restoring this archive writes seccfg and both LK copies. A successful replay of bytes cannot establish that the device would subsequently boot or still accept a recovery connection. Archived AVB fingerprints identify slot A system/product build 20261203023309, vendor 20261224173213 and DTBO 20261203021328. These are component identifiers, insufficient to select a public replacement firmware. The archived B components predate A. See the [first installation record](HARETIC_INSTALL_REVIEW.md).

## What is recoverable today

- Reverified both private export manifests with shasum. They cover 42 page images and 42 originals, plus available inference records. The APK saved under .local/do/rollout matches the live reader SHA-256 `c739b72ca784187b199b969a4dfe9772a2f7715b9e1679af75e3b855581cf02e`. The original firmware archive excludes userdata. These exports cannot restore enrollment, Android Keystore secrets, Wi-Fi or app state.
- Final read-only check passed for the same Haretic build, slot A, reader hash, device owner, HOME, lockdown and power policy. The provider reported 42 pages, no pending request and a stored credential. No credential was read.
- Evidence in ignored .local/do/rollout includes stock.log, stock-layout.log, slot0.txt, slot1.txt, layout.log and simulation.log. Do not publish the backup, identifiers or private book data.

## Conditions to revisit the flash

1. Obtain a supported installation path preserving the working bootloader and recovery access. An in-place upgrade needs a trusted payload plus compatible platform and reader signing or a supported data migration. Repackaging the ZIP alone cannot satisfy this.
2. Establish a current Haretic recovery point and prove that restoration is reachable independently of the new Android system. Rehearse failed boot and recovery on spare hardware before relying on that route. Any data-destructive alternative requires separate consideration of key, Wi-Fi, ownership and book reprovisioning.
3. Validate the actual install artifact and rollback on matching hardware, including authenticated USB after cold boot. Require working HOME, owner enrollment, LOCKED, Wi-Fi, reader recovery and power controls before deployment. No hardware recovery, child-use or production gate passed by simulation.

## Follow-up · private development install archive

The target-files ZIP remains unsuitable for the installer. We now also have a **separate** private clean-install archive from build 194123. Do not select it in the general installer. Its standard recipe includes both LK copies. No firmware, application binaries, keys or device archives belong in Git.

- Builder input SHA-256 matched the Mac copy. Reverified boot, DTBO, product, system, system_ext and vendor with avbtool. Assembled the four raw logical images with the builder's lpmake following its build_super_image.py A/B layout. The sparse-input probes reported invalid sparse magic for the four raw inputs. The assembler accepted them as raw images. simg2img expanded the result to exactly 8,792,064,000 bytes. Mac and Linux copies of the sparse result matched SHA-256 `e8cf0551b625ac6e57d11586bdac5ec5834c60523e4d8902fbdd74d2fefc35fe`.
- Private staging path `.local/do/staging/primeros-20261227-194123-dev-clean-only.tar.xz`, 712,336,576 bytes, SHA-256 `971942b8b33e44370a1efa1478243c335136f8334690c9d0b548e3e54933208a`. The package includes the exact target boot and vbmeta, the new sparse super and three original bvN inputs required by the upstream format. Haretic 1.0.1 accepted its manifest and all six SHA-256 checks during unpack.
- The AVB public-key bytes in the two vbmeta images have the same SHA-256 `7728e30f50bfa5cea165f473175a08803f6a8346642b5aa10913e9d9e6defef6` and rollback index and location zero. Haretic uses flags 1, PrimerOS flags 0. Runtime hashtree enforcement remains untested. Development trust is unsuitable for production. OTA, framework and APK keys are separate. Keeping the individual PrimerOS signer is appropriate only with fresh app state. There is no trusted in-place migration.
- The [offline verifier](../tooling/device/check_clean_install.py) checks both geometry copies, three main and three backup metadata records, checksums, block device, groups, offsets, sizes and the complete logical partition contents. It rejects holes inside any target extent. The signed boot and DTBO descriptors matched the staged inputs.
- The [comparison policy](../tooling/device/clean_policy.py) rejects unknown steps and incomplete, mismatched or ambiguous evidence for protected ranges. An ordinary installer rehearsal wrote 22 simulated partitions. A second host simulation assumed identical auxiliary components and limited simulated changes to para, md_udc, metadata, userdata, super, vbmeta_a and boot_a. It still destroys access to old encrypted data and overwrites the working system. No inference about the actual R1's protected bytes follows from matching fixtures. An upstream installer run does not apply this policy.
- [Interruption rehearsal](../tooling/device/rehearse_interruption.py) created two temporary files modeling a Haretic installation and its snapshot. It seeded real release images, synthetic boot control and copy sources, and markers in a 64 MiB sample of userdata. It tested interruption after the first super write and full clean-install completion. After copying back the affected ranges from the host snapshot in each case, all modeled partition hashes matched the initial state. This exercise excludes USB transfer, hardware power failure, boot, full-size userdata, hardware-bound keys, actual backup restoration and post-boot writes.

## Current Haretic backup status

- The Mac's private Application Support directory for haretic installer contains a separate **Primer live export 194123**. All 127 checksum entries passed. It contains the matching published Haretic archive, the verified installed APK, a limited configuration record, partition maps, available inference records and all 42 pairs of pictures. All 84 JPEGs were compared with the live USB device. No credentials were retrieved. This export cannot restore encrypted Android app data or boot partitions.
- On the current authorized non-root USB shell, super, boot_a and vbmeta_a failed read-access checks. Haretic 1.0.1's independent backup operation requires the R1 to leave Android. The upstream graphical update mode can start installation immediately after backup when no warnings are present. Use the separate backup operation. Local preflight verified the pinned source, libusb availability, original identity reference and space for staging the initial read. The final archive may require extra space if the encrypted data does not compress sufficiently.
- **Pending power-off approval.** Require the same storage identity, A active, both Haretic loaders, unlocked state, original live vbmeta digest and a valid boot record. Keep the current recovery archive in a separate folder from the locked original. A new physical read and offline verification are required. Firmware-only copies cannot restore erased encryption metadata and data together. Even a complete image cannot guarantee that hardware-backed keys survive a wipe.

## 20:14–20:22 UTC · Supervised device session

This supersedes the pending backup described above. The owner approved the 125 GB read, then canceled it and chose to proceed with a clean reinstallation. The Mac saw the original storage identity, Haretic LK on A and B, active A, unlocked state and correct vbmeta. The backup was interrupted during nvdata. No userdata was read, no archive was finished, and the partial staging folder must not be treated as a recovery point. The original pre-Haretic stock backup and the separate Primer live export remain. The installer requested a restart, and ADB reappeared as USB transport 134. Confirmed normal Android boot, unchanged reader digest, device owner and lock task. The Mac's Keychain had a matching network entry. Only its presence was checked.

The owner approved a specific guarded clean installation and fallback to the pinned bvN nightly. The fallback reinstalls Haretic with fresh data. The original rabbitOS backup is excluded. Host simulation used the pinned Haretic installer SimDevice, a clean Haretic base, both real packages, a protected-range comparison, a complete simulated write trace and a per-piece comparison before allowing the installer's built-in write/readback. It rejected a modified LK fixture before any writes, then completed simulated PrimerOS and Haretic clean installs. The public key derived by the Mac's ADB utility matched the candidate's embedded host allowlist.

On USB 134 at 99% battery with AC to the Mac, the approved shutdown reached the installer. The identity, active slot, bootloader state, release digest and protected content checks passed. The dry run planned 145 chunks. At 20:19:58 UTC a device read failed while repeating comparisons, before the installer entered its write loop. **Zero installer storage writes.** The error path requested a normal restart. A transient preloader enumeration was followed by absence from the Mac's USB inventory. The cause of the read failure and subsequent boot state remain unknown. Do not infer a successful restart from a reset request.

Before a retry, require a verified reconnection to the same R1 and a stable read-only comparison of 2,272,280,576 bytes against the local Haretic release. The new check covers boot, vbmeta and all supplied sparse super payload runs from 1 MiB onward, excluding dynamic partition metadata and omitted sparse regions. It passed on a Haretic host fixture. No automatic retry or fallback is running. No secrets or physical installer program in Git.
