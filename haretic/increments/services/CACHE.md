# Restore an incremental Android services build

The private SFO3 Spaces checkpoint contains the Android checkout and compiler output in `/work`, the five sets of services artifacts, reports, build scripts and logs. The starting state has the [1750 policy](../voice/STAGE5.md) applied. Use this for the next incremental change. Keep other build archives separate. Never combine the layers or flash a ZIP found in the compiler tree.

## Verified 1750 checkpoint · 2026-12-30 UTC

The private Space holds 107 objects totaling 109,923,153,132 bytes. There are 103 compressed parts, three supporting files and the manifest. Use the stage scripts at `c30a040` for this checkpoint. The bucket name and access credentials stay outside source control.

```bash
PIN=a416764c17e1ce9a211fe2984e3898da85a702c05bcb45c550a545715a8c2a1a
RAW_PIN=fabd5112c9c22e19e1def34bd5a833da05e4d7a6ed0eed056f1506ebce92880c
```

The builder compared the archive to the original tree, uploaded it directly to Spaces, then read back all objects against the pinned manifest. Anonymous requests for the manifest and first part returned HTTP 403. The warm verifier passed on the original tree. On 2026-12-30 UTC, a fresh builder restored all 107 objects, passed warm verification and compiled the [stage 6 services update](../voice/STAGE6.md#0200-build--2026-12-30-utc) in 5 minutes 27 seconds after restore. The earlier cold archive is still on the Mac only.

## Prepare a disposable builder

- Use the original Ubuntu 24.04 x86-64 environment, 32 GiB memory, 48 GiB swap and 640 GB disk. Match the package versions in `packages.tsv`. Preserve Android's sandbox, the path-specific nsjail setup and build limits. Keep the private builder and bucket in the same region.
- Use the unprivileged account `builder` with UID and GID 1000. Create empty private directories `/work` and `/restore` owned by that account. Use a fresh `/restore/cache` for each snapshot. Only resume a partial download from the same manifest.
- Stage [cache_restore.py](../../linux/cache_restore.py) and the matching repository's `haretic/increments/{services,button,voice,watchdog}` and `haretic/watchdog` under `/stages`, preserving paths. Use the same source revision as the checkpoint for verification. Keep these scripts outside the Android tree.
- Verify the SSH host identity independently. Use a temporary Spaces key with read access restricted to the private bucket. Keep its key ID and secret in the signing process environment on the Mac only. The signer needs Python 3.11+ and boto3. The builder uses the Python standard library.

## Fetch from Spaces

Set `SPACES_BUCKET` to the private bucket name and `PIN` to the independently recorded SHA-256 of SHA256SUMS. Supply `SPACES_ACCESS_KEY_ID` and `SPACES_SECRET_ACCESS_KEY` privately. Disable shell tracing. The command streams short-lived URLs over authenticated SSH. Do not log them. Here `primer-builder` denotes the verified SSH alias.

```bash
set -euo pipefail
[[ "$PIN" =~ ^[0-9a-f]{64}$ ]]
python3 -IB haretic/linux/cache_restore.py sign "$SPACES_BUCKET" - "$PIN" |
  ssh -T -o StrictHostKeyChecking=yes builder@primer-builder \
    "python3 -IB /stages/haretic/linux/cache_restore.py fetch $PIN /restore/cache"
```

The dash retrieves the small manifest from Spaces. A local copy of SHA256SUMS also works. The signer checks the digest before signing any object. Both modes fetch and verify the remote manifest. Replace `fetch $PIN /restore/cache` with `verify $PIN` to stream and check the entire archive without saving parts. Downloads publish each file only after a size and hash check. A retry rechecks existing parts and never overwrites a mismatch. Revoke the read key after use, including on failure.

## Verify and expand as builder

Set `RAW_PIN` to the independently recorded SHA-256 of `services-results/raw.json`. Keep the original source timestamps and absolute paths. Only extract a private archive with a trusted pin. The lock file is intentionally recreated on the new host.

```bash
set -euo pipefail
umask 077
test "$(id -un)" = builder
test "$(id -u):$(id -g)" = 1000:1000
test -d /work && test ! -L /work
test -z "$(find /work -mindepth 1 -print -quit)"
cd /restore/cache
printf '%s  SHA256SUMS\n' "$PIN" | sha256sum -c -
sha256sum -c SHA256SUMS
# Feed only the verified parts, in manifest order.
awk '$2 ~ /^workspace[.]zst[.]part-[0-9]+$/ {print $2}' SHA256SUMS |
  xargs cat | zstd -dc | tar --format=posix --no-same-owner -xpf - -C /work
cd /work
sha256sum -c /restore/cache/anchor.sha256
touch .sync.lock
flock -n .sync.lock python3 -B /stages/haretic/increments/services/raw.py --verify-warm "$RAW_PIN"
```

The verifier checks the pinned source changes, hardware features, FaceUnlock library, five artifact sets, reports, live services files and Ninja log. It never invokes the compiler. The cold preflight and `raw.py --build` both expect earlier states. Do not rerun them here. Make new changes on a disposable restore with a new stage name, separate report and the same build lock. Avoid a sync or clean that discards incremental state. Verify the changes and use the [independent packaging checks](../README.md) before considering any hardware test.
