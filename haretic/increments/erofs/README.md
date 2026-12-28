# Haretic system EROFS experiment

Build a separate, unsigned filesystem from a trusted raw system image. Supply an
independently verified image and source-built JAR as read-only inputs. The
script neither verifies their provenance nor validates DEX, signatures, ART
preoptimization or Android compatibility. It never copies trailing partition
data, changes AVB or boot, accesses hardware, or creates a flashable release.
Keep inputs, scratch and outputs private and outside Git.

Use an unprivileged Linux account with Python 3.10+, a case-sensitive private
scratch filesystem supporting hard links, and Android host erofs-utils 1.8.3
with LZ4HC on PATH. Allow 5 GiB free including temporary space. Run from the
repository root with absolute paths in SYSTEM, SERVICES and SCRATCH. Each output
name must be new.

```sh
python3 -B haretic/increments/erofs/test_rebuild.py
python3 -B haretic/increments/erofs/rebuild.py "$SYSTEM" "$SCRATCH/control.erofs" --roundtrip
python3 -B haretic/increments/erofs/rebuild.py "$SYSTEM" "$SCRATCH/experiment.erofs" --services "$SERVICES"
```

The [upstream changelog](https://github.com/erofs/erofs-utils/blob/dev/ChangeLog)
records experimental tar input in 1.7. The tested 1.8.3
[tar importer](https://github.com/erofs/erofs-utils/blob/v1.8.3/lib/tar.c)
accepts PAX SCHILY.xattr records including raw binary values. This avoids
applying security labels, capabilities and Android ownership on the host.
The reader follows the [1.8.3 on-disk format](https://github.com/erofs/erofs-utils/blob/v1.8.3/include/erofs_fs.h)
for the observed 4 KiB Android profile with plain or inline directories,
whole-second inode timestamps, single-linked files and security xattrs.
Unsupported metadata stops the build. Use only with trusted upstream images.
This limited reader is not a general-purpose filesystem validator.

fsck.erofs extracts file data without privileges. The script streams a sorted
tar to mkfs.erofs, compares the full path set, types, modes, UIDs, GIDs, inode
times, security attributes, symlink targets, filesystem UUID and build epoch,
then independently extracts the result and compares every file by SHA-256.
Only system/framework/services.jar can take a different payload and size.
Compression and physical layout may differ. Output appears only after checks.

## HOST evidence

Local Docker Linux amd64, UID 65534, no network or capabilities, read-only
inputs, Python 3.13.15, Android erofs-utils 1.8.3. The synthetic test passed
a replacement and rejected an identical replacement, existing output, lost
capability and same-size payload corruption. The upstream control run passed
all 3,486 entries including 2,880 regular files, 322 symlinks and two files
with capabilities. The temporary control output was discarded.

| Item | SHA-256 |
|---|---|
| Raw input | c2b2a49d078c7a164a40bd4030c416e4d9dc3d56bac6d656fa8f7291143bfae1 |
| fsck.erofs | ed1580a680ca735b901aa0a6520ec61d99cebeff7aa577729760cb9eadb94639 |
| mkfs.erofs | e6a851c4807c8ee96812fc17eadd0d064341cbc3f54f1efa872a9b522aa7cc5b |
| Control EROFS, 844,660,736 bytes | eebc828de8ad4c30c63f51a1c6a1034fd75181c8c6e20b4b52fbb32966e42317 |

This control tested the unmodified upstream JAR. The replacement test used
synthetic bytes. Neither establishes bootability or device behavior.
