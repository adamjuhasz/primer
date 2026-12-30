# Following Haretic

This guide reproduces the integrated source experiment. For the supervised unit see the [1750 hardware record](../docs/HARDWARE_SESSION.md#stage-5-linked-side-button-update) and [incremental build](increments/README.md). A source replay does not qualify an integrated image for installation.

Keep Primer in this repository. Treat the Linux Android checkout as disposable. The connected build changes four Git projects. The R1 kernel stays with its matching Haretic hardware release.

| Project | Primer changes |
| --- | --- |
| device/rabbit/r1 | Product selection, R1 defaults, media and reader import |
| build/make | Product build rules |
| frameworks/base | Focused reader, button handling, watchdog, authenticated maintenance |
| packages/apps/Launcher3 | One HOME priority change in the Quickstep manifest |

## Check for changes

Run from the PrimerOS repository. The first command contacts public Git remotes. The others work offline.

```sh
make check-upstream
make compare-haretic MANIFEST=/private/resolved.xml
make compose-haretic ANDROID_TREE=/work/android PATCH_DIR=/private/new-patches
```

- The watcher compares the latest dated release tag, manifest HEAD, experimental kernel HEAD and each Haretic branch in the resolved source lock. Differences include review links. It never fetches firmware or updates pins. A matching tag does not authenticate release bytes. The Python commands return 0 for a match, 1 for a difference and 2 for an incomplete check. Make reports failures as nonzero.
- On Linux, generate the comparison input with `repo manifest -r -o /private/resolved.xml` in the Android tree. Keep raw XML private. The lock stores project paths, repository names, commit IDs and Haretic branch names. It excludes URLs and credentials. Review remote provenance separately. Two historical repository aliases are normalized only for matching reviewed revisions.
- Composition reads the four Git HEADs into temporary directories and ignores edits in the working tree. It rehearses changes even on a new revision but refuses export until reviewed. Omit PATCH_DIR for rehearsal only. A fresh export contains four Git patches and SHA256SUMS. Treat exports as private build output. Never edit generated patches. Use `python3 haretic/compose.py /work/android --verify-applied` to check affected paths in an existing build. This check does not inventory unrelated files or verify hardware.

## Recreate the pinned source base

Use the manifest revision in sources.json and the [private Linux setup](README.md#integrate-on-a-linux-builder). Before an authorized sync, put primer.xml and the separately approved firmware project into .repo/local_manifests. Generate a third fragment for the inherited projects. Use absolute paths for BUNDLE and ANDROID_TREE throughout.

```sh
python3 "$BUNDLE/manifest_lock.py" --overlay "$ANDROID_TREE/.repo/local_manifests/zz-pins.xml"
```

This adds 1,229 extend-project entries while leaving upstream groups, copy rules and remotes intact. With the 23 explicit pins and one separate firmware project the manifest should resolve to 1,253 projects. The fragment only writes a new file. It cannot perform a sync. For an update evaluation, use a separate checkout without this generated fragment and explicitly select the new revisions of any directly pinned projects.

## Stage the connected edition

Run as an unprivileged x86-64 Linux builder in a fresh checkout. Verify the source bundle and [prepare the matching hardware stack](README.md#reuse-the-matching-hardware-stack) first. Use an exclusive workspace. Run this sequence once instead of stacking the offline and historical incremental recipes.

```sh
cd "$ANDROID_TREE"
repo manifest -r -o /private/resolved.xml
python3 "$BUNDLE/compose.py" . --manifest /private/resolved.xml
python3 "$BUNDLE/compose.py" . --manifest /private/resolved.xml --apply
python3 "$BUNDLE/compose.py" . --verify-applied
```

The first pass includes the full lock comparison, source preflight and 113 release input hashes. The second repeats the checks, verifies that all four projects are clean, checks all patches, applies them and verifies the results. Git writes across repositories are not atomic. Discard the disposable checkout after an interrupted apply. Never reset a developer's tree.

The source stack intentionally omits the signed connectedOs APK, authorized ADB public keys and artwork binaries. After verifying the connected APK signer and manifest with inspect_reader.py, supply these inputs separately. Use the paths below in the same Linux shell. The source bundle's top-level PrimerBook.apk is the offline appliance and cannot substitute for SIGNED_READER.

```sh
set -eu
umask 077
target=device/rabbit/r1/primer
for name in PrimerBook.apk bootanimation.zip shutdownanimation.zip maintenance.pub; do
    test ! -e "$target/$name" && test ! -L "$target/$name" || exit 1
done
install -m 600 "$SIGNED_READER" "$target/PrimerBook.apk"
install -m 600 "$BUNDLE/bootanimation.zip" "$BUNDLE/shutdownanimation.zip" "$target/"
PYTHONPATH="$BUNDLE" python3 - "$AUTHORIZED_HOST_PUB" <<'PY'
from pathlib import Path
import sys
from linux.usb_maintenance import KEYS, public_keys
keys = public_keys([Path(arg) for arg in sys.argv[1:]])
with Path(KEYS).open("xb") as output:
    output.write(keys)
PY
```

Keep these files private. Use only the reviewed public host identity. Keep signer keys and API credentials out of the checkout. Build the user target and run check-vintf-all. See the [incremental engineering checks](increments/README.md) in the PrimerOS repository. Use --launcher with the partition and USB checks, --host-management with the USB check and --branding with the partition check. Validate the archive and install simulation independently.

## Review an upstream update

1. Run the watcher. Review the release notes and compare links, including manifest, device tree, framework, launcher and kernel changes. A pure Lineage or AOSP change can appear only in the resolved comparison.
2. In a separate authorized candidate tree, export the resolved XML. Run `python3 haretic/manifest_lock.py /private/candidate.xml --write /private/candidate.lock` against the old pins. It writes a new file before reporting differences. Review additions, removals and changed revisions. Run the patch rehearsal and address conflicts in the original layer files listed in preflight.py and compose.py.
3. In one local review commit, update sources.json, primer.xml, resolved.lock and affected fixture hashes. Review the launcher transform's before and after digests and each changed policy assumption. Remove any customization that upstream now supplies. Regenerate the inherited pins and compare a fresh manifest again.
4. For a hardware release change, independently verify the new archive and extracted images. Review the pinned digests and formats in linux/prepare_release.sh, the extraction and import helpers, branding/early.py and release-inputs.sha256. Keep the kernel, DTB, DTBO, 13 modules and vendor inputs from one compatible release together. The experimental source kernel has differing storage configuration. A new commit there is a review signal only.
5. Run `make test-host test-haretic build-stock-lab build lint`, the guarded virtual reader tests, fresh composition, Linux build, image audits and installation simulation. Retain the previous known build and source lock for rollback. Hardware boot, recovery, power, radio and gesture tests remain independent gates. No command in the update tools changes a device.
