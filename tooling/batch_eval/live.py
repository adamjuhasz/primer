"""Opt-in synthetic image benchmark. Run as a module from the repository root."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import fcntl
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import time

from PIL import Image

from tooling.story_eval import router

ROOT = Path("bench/results/batch-eval")
RESERVE = Decimal("0.20")
BUDGET = Decimal("4")
KLEIN = "black-forest-labs/flux-3-image-klein"
GEMINI = "google/gemini-3.1-flash-lite-image"
STYLE = ("A watercolor picture book illustration with soft paper texture, clear silhouettes, "
         "no text, no lettering. A small round turquoise hedgehog with a yellow scarf and "
         "a single red star on its forehead. ")
OPENING = "The hedgehog stands beside a little blue pond, holding a red paper boat."
SCENES = (
    "The hedgehog folds a large red paper boat on a wooden table in a sunny garden.",
    "The hedgehog launches the red paper boat into a blue pond as a yellow duck watches.",
    "The hedgehog runs along the shore as a gust blows the red paper boat past tall reeds.",
    "The hedgehog and the yellow duck sit together on a pink rock under a rainbow.",
)


def body(model, prompt, reference=None):
    provider = dict(data_collection="deny", allow_fallbacks=False)
    if model == KLEIN:
        provider["only"] = ["black-forest-labs"]
    payload = dict(model=model, prompt=prompt, n=1, aspect_ratio="3:4",
                   resolution="768" if model == KLEIN else "1K",
                   output_format="jpeg", response_format="b64_json", provider=provider)
    if reference:
        encoded = base64.b64encode(reference).decode()
        payload["input_references"] = [dict(type="image_url", image_url=dict(
            url="data:image/jpeg;base64," + encoded))]
    return json.dumps(payload, sort_keys=True).encode()


def send(raw):
    key = router.api_key()
    conn = http.client.HTTPSConnection("openrouter.ai", timeout=90)
    try:
        conn.request("POST", "/api/v1/images", raw,
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        data = response.read(16_777_217)
        if len(data) > 16_777_216 or key.encode() in data:
            raise ValueError("Invalid response")
        return json.loads(data)
    finally:
        conn.close()


def call(name, raw, post=send, *, formats=("JPEG",), extension="jpg", folder=None):
    folder = ROOT if folder is None else folder
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"call-{name}.json"
    image = folder / f"{name}.{extension}"
    sha = hashlib.sha256(raw).hexdigest()
    with (folder / "budget.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists():
            old = json.loads(path.read_text())
            if old["sha"] != sha or "image" not in old:
                raise RuntimeError("Changed input or unresolved receipt")
            cached = image.read_bytes()
            if hashlib.sha256(cached).hexdigest() != old["image"]:
                raise ValueError("Changed image")
            return cached
        rows = [json.loads(p.read_text()) for p in folder.glob("call-*.json")]
        charges = [Decimal(row.get("cost", row["reserved"])) for row in rows]
        if any("error" in row for row in rows) or any(not 0 <= x <= RESERVE for x in charges):
            raise RuntimeError("Stopped after failed call")
        if sum(charges) + RESERVE > BUDGET or len(rows) >= 14:
            raise RuntimeError("Budget exhausted")
        row = dict(sha=sha, reserved=str(RESERVE))
        router.write(path, row)
    started = time.monotonic()
    try:
        reply = post(raw)
        row["seconds"] = round(time.monotonic() - started, 3)
        usage = reply["usage"]
        cost = Decimal(str(usage["cost"]))
        if not cost.is_finite() or cost < 0 or usage.get("is_byok"):
            raise ValueError("Unusable usage")
        row["cost"] = str(cost)
        if cost > RESERVE or reply.get("error"):
            raise ValueError("Unexpected response")
        item, = reply["data"]
        raw_image = base64.b64decode(item["b64_json"], validate=True)
        with Image.open(io.BytesIO(raw_image)) as picture:
            if picture.format not in formats or max(picture.size) > 4096:
                raise ValueError("Invalid image")
            picture.load()
            row["size"] = picture.size
            row["format"] = picture.format
        image.write_bytes(raw_image)
        row["image"] = hashlib.sha256(raw_image).hexdigest()
    except Exception as exc:
        row["error"] = type(exc).__name__
        router.write(path, row)
        raise
    router.write(path, row)
    return raw_image


def run(group):
    opening = call("opening", body(KLEIN, STYLE + OPENING))
    report = ROOT / f"wall-{group}.json"
    if group == "opening" or report.exists():
        return
    if any(ROOT.glob(f"call-{group}*.json")):
        raise RuntimeError("Partial group. Inspect receipts before proceeding.")
    started = time.monotonic()
    generate(group, opening)
    router.write(report, {"seconds": round(time.monotonic() - started, 3)})


def generate(group, opening):
    model = GEMINI if group == "gemini" else KLEIN
    if group == "sheet":
        prompt = ("Create a precise 2 by 2 grid of four equal portrait illustrations. "
                  "Each fills its quadrant edge to edge. No borders, gutters or labels. "
                  "In row-major order, top left, top right, bottom left, bottom right: "
                  + " ".join(f"{i}. {scene}" for i, scene in enumerate(SCENES, 1)))
        call("sheet", body(model, STYLE + prompt, opening))
        return
    def page(i, ref):
        return call(f"{group}-{i}", body(model, STYLE + SCENES[i], ref))
    if group == "chain":
        previous = opening
        for i in range(4):
            previous = page(i, previous)
    else:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda i: page(i, opening), range(4)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("group", choices=["opening", "chain", "shared", "sheet", "gemini"])
    cli.add_argument("--live", action="store_true", required=True)
    args = cli.parse_args()
    router.api_key()
    try:
        run(args.group)
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
