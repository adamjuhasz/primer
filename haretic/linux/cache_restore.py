"""Stream a private build cache to a fresh Linux builder over HTTPS.

Sign on the Mac with a short-lived bucket read key. Pipe the result through
verified SSH. Never write the ticket to a log, disk or a command argument.
The builder independently checks a trusted manifest digest before each file.
"""
import argparse
import concurrent.futures
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit

DOMAIN = "sfo3.digitaloceanspaces.com"
INDEX = "SHA256SUMS"
LIMIT = 1024 ** 3
MAX_INDEX = 64 * 1024


def parse_manifest(data, pin):
    if len(data) > MAX_INDEX or hashlib.sha256(data).hexdigest() != pin:
        raise ValueError("Unrecognized manifest")
    lines = data.decode("ascii").removesuffix("\n").split("\n")
    if not 1 <= len(lines) <= 256:
        raise ValueError("Wrong number of entries")
    result = {}
    for row in lines:
        entry = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9._-]{1,128})", row)
        if not entry or entry[2] in (".", "..", INDEX) or entry[2] in result:
            raise ValueError("Invalid or repeated cache filename")
        result[entry[2]] = entry[1]
    return result


def validate_prefix(bucket, pin):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket):
        raise ValueError("Unexpected bucket name")
    if not re.fullmatch("[0-9a-f]{64}", pin):
        raise ValueError("Unexpected cache digest")


def validate_url(url, bucket, pin, name):
    # No redirects, path substitutions, fragments, ports, or alternate origins.
    validate_prefix(bucket, pin)
    if not re.fullmatch("[!-~]{1,4096}", url):
        raise ValueError("Invalid cache request")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc != f"{bucket}.{DOMAIN}" or "#" in url or
            parsed.path != f"/cache/{pin}/{name}"):
        raise ValueError("Unexpected object")
    query = parse_qs(parsed.query, strict_parsing=True)
    if (not re.fullmatch("[0-9a-f]{64}", query.get("X-Amz-Signature", [""])[0]) or
            not 0 < int(query.get("X-Amz-Expires", [0])[0]) <= 3600):
        raise ValueError("Missing signature or unsupported lifetime")
    return parsed


def ticket(client, bucket, manifest, pin):
    validate_prefix(bucket, pin)
    if manifest is None:
        # An independent pin suffices even if the original Mac is unavailable.
        obj = client.get_object(Bucket=bucket, Key=f"cache/{pin}/{INDEX}")
        with closing(obj["Body"]) as body:
            manifest = body.read(MAX_INDEX + 1)
    expected = parse_manifest(manifest, pin)
    links = {}
    for name in [*expected, INDEX]:
        link = client.generate_presigned_url("get_object", ExpiresIn=3600,
            Params={"Bucket": bucket, "Key": f"cache/{pin}/{name}"})
        validate_url(link, bucket, pin, name)
        links[name] = link
    return {"bucket": bucket, "manifest": manifest.decode("ascii"), "links": links}


def receive(payload, pin, directory, workers=4):
    data = payload["manifest"].encode("ascii")
    expected = parse_manifest(data, pin)
    expected[INDEX] = pin
    if set(payload["links"]) != set(expected):
        raise ValueError("Incomplete cache ticket")
    links = {name: validate_url(url, payload["bucket"], pin, name)
             for name, url in payload["links"].items()}
    if directory is not None:
        directory.mkdir(mode=0o700, exist_ok=True)
        if (not directory.is_dir() or directory.is_symlink() or directory.stat().st_uid != os.geteuid()
                or directory.stat().st_mode & 0o077):
            raise ValueError("Use a private directory owned by the builder")

    def fetch(name):
        path = directory / name if directory is not None else None
        if path is not None and (path.exists() or path.is_symlink()):
            if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
                raise ValueError("Unsafe existing cache file")
            with path.open("rb") as saved:
                if hashlib.file_digest(saved, "sha256").hexdigest() != expected[name]:
                    raise ValueError("Existing file differs from the manifest")
            return path.stat().st_size
        link = links[name]
        connection = http.client.HTTPSConnection(link.hostname, timeout=90)
        temporary = None
        try:
            connection.request("GET", link.path + "?" + link.query)
            response = connection.getresponse()
            length = int(response.getheader("Content-Length", "-1"))
            if response.status != 200 or not 0 < length <= (MAX_INDEX if name == INDEX else LIMIT):
                raise ValueError("Unexpected download response")
            digest = hashlib.sha256()
            size = 0
            if path is not None:
                temporary = tempfile.NamedTemporaryFile(dir=directory, delete=False)
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > length:
                    raise ValueError("Oversized cache object")
                digest.update(chunk)
                if temporary is not None:
                    temporary.write(chunk)
            if size != length or digest.hexdigest() != expected[name]:
                raise ValueError("Incomplete or corrupt cache object")
            if temporary is not None:
                temporary.flush()
                os.fsync(temporary.fileno())
                temporary.close()
                os.link(temporary.name, path)
            return size
        finally:
            connection.close()
            if temporary is not None:
                temporary.close()
                os.unlink(temporary.name)

    total = fetch(INDEX)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(fetch, name) for name in expected if name != INDEX]
        for n, job in enumerate(concurrent.futures.as_completed(jobs), 1):
            total += job.result()
            if n % 10 == 0:
                print(f"Checked {n}/{len(jobs)} cache entries", flush=True)
    print(f"Verified {len(expected)} objects, {total} bytes, manifest {pin}", flush=True)
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    sign = modes.add_parser("sign")
    sign.add_argument("bucket")
    sign.add_argument("manifest", type=Path, help="local SHA256SUMS, or - to read it from the bucket")
    sign.add_argument("pin")
    for mode in ("fetch", "verify"):
        sub = modes.add_parser(mode)
        sub.add_argument("pin")
        if mode == "fetch":
            sub.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.mode == "sign":
        if sys.stdout.isatty():
            parser.error("Pipe the ticket directly to the verified remote process")
        import boto3
        from botocore.config import Config
        client = boto3.client("s3", endpoint_url="https://" + DOMAIN, region_name="sfo3",
            aws_access_key_id=os.environ["SPACES_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["SPACES_SECRET_ACCESS_KEY"],
            config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
        manifest = None if args.manifest == Path("-") else args.manifest.read_bytes()
        json.dump(ticket(client, args.bucket, manifest, args.pin), sys.stdout)
    else:
        receive(json.loads(sys.stdin.buffer.read(2 * 1024 * 1024)), args.pin,
                args.directory if args.mode == "fetch" else None)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # An HTTP/SDK exception may echo a live signature.
        raise SystemExit(f"Cache operation failed ({type(error).__name__})") from None
