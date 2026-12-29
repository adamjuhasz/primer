# Forward return from stage 5 to the stage 4 reader relay

The [host tool](../../../tooling/device/restore_voice.py) prepares an offline recovery archive for a supervised R1 running `haretic-20261229-1750-primerlink`. The installer recognizes `haretic-20261229-1800-restored` as a forward update. It restores the stage 4 voice relay and keeps the stage 3 artwork. The existing 1100 return predates stage 5 and would restore the earlier stage 3 relay.

## Inputs and checks

Use the repository root on the Mac with the pinned Haretic installer sources, checked 20261222 nightly, Android AVB tool and public AOSP development test key already on disk. The source is the trusted `.local/increments/host-run/base4` build. Its original `super.img` and `vbmeta.img` hashes also matched the separate `.local/increments/base4` copies. The builder pins each logical image, the DTBO descriptor and the stock boot, DTBO, logo and LK files. Run as an unprivileged user. The output directory must be new. Keep existing archives and evidence private.

```sh
python3 -IB tooling/device/test_restore_voice.py -v
python3 -IBu tooling/device/restore_voice.py
```

The builder verifies stage 4 AVB, regenerates the signed metadata with the new version and compares every descriptor. The header, public key, boot policy and all descriptor values except the version must match stage 4. It copies the original sparse super image and uses the pinned stock packer. The tool unpacks the result to private temporary storage, checks the manifest and payloads, verifies the signature and hash trees, and compares the simulated update sequence and byte counts against the pinned stock updater. It publishes the archive and receipts under `.local/raw-build/rollback` only after validation.

## Limits

The simulator supplies the stage 5 version and uses synthetic storage with readback. The file-backed rehearsal below also tests both actual packages in order. The update simulation skips userdata, metadata and md_udc. The normal installer rewrites both LK copies with their existing payload. Physical boot, data retention, device identity and recovery still require separate checks. This procedure never connects to a device.

A firmware return leaves the reader APK in place. Pair it with a stage 4 compatible reader and recheck the voice controls. **Release the second press before eight seconds** on stage 4. A ten-second hold can request shutdown. Keep a compatible reader backup and separate hardware recovery evidence.

## Host evidence

The six offline tests passed. The Mac build produced `haretic-20261229-1800-restored-r1_bvN.tar.xz` at 1,465,524,292 bytes. All four extracted logical images matched stage 4. AVB verified boot, DTBO and all four hash trees. The simulated 1700 to 1800 update matched the stock order and byte counts across 16 operations.

| Item | SHA-256 |
| --- | --- |
| Stage 4 and return super.img | `1b6eee515f7fcb2d80ea8493af69feaeb106d431b23f09ccb630afba74606f1d` |
| Stage 4 vbmeta.img | `a83abd3215195a8de2fb39b41eb58fb6e9037e6850ed29bfdcff4994b382663f` |
| Return vbmeta.img | `cb131e6f3aa81231008336ca16ec8802e9484d5f5ac8bccbfa9d0bddb373430d` |
| Return boot metadata digest | `45b088ecf4f9fca7933f6e3ac2eb3541877cc538d211367ddee0baefcd51a52b` |
| Return archive | `9b978b3cd8f605cbdef09a1fa19fa45d214990b7fda4e85f254f20a58df12389` |

To recheck the saved archive without rebuilding, use its independently recorded digest.

```sh
python3 -IBu tooling/device/restore_voice.py --verify-sha256 9b978b3cd8f605cbdef09a1fa19fa45d214990b7fda4e85f254f20a58df12389
```

## File-backed update rehearsal

Run the [rehearsal](../../../tooling/device/rehearse_key.py) after checking both archives independently. Use the SHA-256 of the reviewed stage 5 package as `KEY_SHA`. The default location is `.local/increments/base5-linked/haretic-20261229-1750-primerlink-r1_bvN.tar.xz`. Supply `--key-archive` with an absolute path if the reviewed package is elsewhere. Keep the verified 1800 archive in `.local/raw-build/rollback`.

```sh
python3 -IB tooling/device/test_rehearse_key.py -v
python3 -IBu tooling/device/rehearse_key.py --key-sha256 "$KEY_SHA" \
  --return-sha256 9b978b3cd8f605cbdef09a1fa19fa45d214990b7fda4e85f254f20a58df12389
```

The pinned installer runs against one sparse temporary file. The pinned local `simdata.py` supplies a synthetic GPT, unlocked state, slot A record and partition markers. The tool loads the stage 4 super runs, boot metadata, boot, DTBO, LK and logo. It reads back the installed version and variant through the installer before and after each update. Both legs must complete the expected 16 operations. Each leg compares all written super runs with the archive, checks the boot, DTBO, LK and logo partitions byte for byte and compares the first 4 KiB of metadata, md_udc, seccfg and synthetic userdata. The simulator rejects writes outside the allowed update partitions. The checks cover the installer and written bytes. They cannot establish hardware boot or retention of actual user data.

The smaller check below skips stage 5. Its only transition is from the original 1000 package to the 1800 return.

```sh
python3 -IBu tooling/device/rehearse_key.py --return-only \
  --return-sha256 9b978b3cd8f605cbdef09a1fa19fa45d214990b7fda4e85f254f20a58df12389
```

HOST passed the four targeted tests and the return-only check. The installer detected 1000 and 1800 from storage. All 16 operations completed and 2,239,066,112 super bytes matched. The first Mac attempt encountered the system’s `/var` alias. Resolving the private scratch root before extraction kept the checks against linked images intact.

**HOST PASS · December 29** · The full run used stage 5 SHA-256 `fcf794205053dfc3a69635f921236983df87f6a719f700912b96d44b1e61e6f0` and the return SHA-256 above. On the same temporary disk the stock installer detected 1000, applied 1700, detected 1700, applied 1800 and detected 1800. Each leg completed 16 operations and matched 2,239,066,112 bytes of populated super extents. The fixed partition checks and synthetic protected markers passed both times. The last readback matches stage 4 services with the forward 1800 version stamp. No physical boot or rollback was tested.

**HOST PASS · 1750-primerlink, December 29** · The Mac checked the [new stage 5 archive](STAGE5.md#1750-build-and-verification-on-2026-12-29) against SHA-256 `8a6efce0ff1ab35bfbcd4db47ba2d3a5a1eda276d603ea44b5462ed25f053940` and used the same verified 1800 return package. The stock installer independently identified 1000, then 1750, then 1800 on the same temporary disk. Both legs passed all 16 operations, fixed-partition and protected-marker checks, and readback of 2,239,066,112 populated super bytes per leg. The real R1 remains on 1000. This rehearsal gives no physical boot or data-retention guarantee.
