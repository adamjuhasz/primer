# Android artwork only

Use the unprivileged Linux environment in [EROFS](../erofs/README.md) with
JDK 17 and private absolute paths outside Git. Supply the 698,073,088-byte
raw product filesystem from the verified 20261222 nightly, starting at byte
1,337,982,976 of expanded super. The helper checks the raw SHA-256.

```sh
python3 -B haretic/increments/artwork/test_product.py
python3 -B -m unittest haretic.branding.test_boot
python3 -B haretic/increments/artwork/product.py "$PRODUCT" "$SCRATCH/product.erofs" "$MOVIE" "$PNG"
```

The standard movie path serves both themes through the existing dark symlink.
The stock product lacks a shutdown archive. Add one with the stock movie's
ownership, mode, timestamp and SELinux label. The existing branding validator
requires 111 silent stored RGB frames at 480×640, with a final frame identical
to the supplied PNG. Shutdown loops that still. Leave the userspace reboot
selection, early splash, loader, kernel and other partitions alone. A custom
selector or higher-priority animation elsewhere could override these paths.
Check the actual loader and competing files before integration.

HOST Mac inventory confirmed the paths and link. The synthetic layout test
and existing branding test passed with Python 3.14 and JDK 17. Stage 3
repacked the product filesystem. [Stage 6](../voice/STAGE6.md) keeps that exact artwork. The [1750 session](../../../docs/HARDWARE_SESSION.md#stage-5-linked-side-button-update) verified boot. Visual continuity and shutdown playback remain unverified.
