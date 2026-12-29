"""Export verified single-page observations offline, without mutating any receipts."""
import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path

from PIL import Image

from . import detail, live, sequence

OUTPUT = Path("docs/evidence/illustrations-20261229.csv")
SCENES = ("Fern tunnel", "Purple flower", "Storm on a lily pad", "Waterfall",
          "Sandcastle", "Hammock under the stars")
COLUMNS = ("scene", "model", "resolution", "seconds", "width", "height", "bytes", "cost_usd")


def observation(folder, name, scene, body):
    row = json.loads((folder / f"call-{name}.json").read_text())
    if "error" in row or row["sha"] != hashlib.sha256(body).hexdigest():
        raise ValueError("Unresolved receipt or changed request")
    data = (folder / f"{name}.jpg").read_bytes()
    if hashlib.sha256(data).hexdigest() != row["image"]:
        raise ValueError("Changed image")
    with Image.open(io.BytesIO(data)) as image:
        if image.format != "JPEG" or list(image.size) != row["size"]:
            raise ValueError("Unexpected image format or dimensions")
        width, height = image.size
        image.verify()
    seconds, cost = Decimal(str(row["seconds"])), Decimal(row["cost"])
    if not seconds.is_finite() or seconds < 0 or not cost.is_finite() or not 0 <= cost <= live.RESERVE:
        raise ValueError("Invalid timing or charge")
    request = json.loads(body)
    return (scene, request["model"], request["resolution"], seconds, width, height, len(data), cost)


def opening_reference():
    reference = (live.ROOT / "opening.jpg").read_bytes()
    if hashlib.sha256(reference).hexdigest() != "b98b7beddf60bdca3e482b1dc58d26fe05632e59a282f87b31d9d072f01c96a1":
        raise ValueError("Changed synthetic reference")
    return reference


def export(path=OUTPUT):
    reference = opening_reference()
    rows = [observation(detail.OUT, name, "Umbrella on a mossy log", body)
            for name, body in detail.requests(reference)]
    for index, beat in enumerate(sequence.BEATS):
        for route, (_, model, size) in enumerate(sequence.ROUTES):
            body = sequence.payload(model, size, beat, reference)
            rows.append(observation(sequence.OUT / str(index), str(route), SCENES[index], body))
    if len(rows) != 42 or len({row[:3] for row in rows}) != 42:
        raise ValueError("Incomplete or duplicate observations")
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    path.write_text(buffer.getvalue(), encoding="utf-8")
    print(f"Exported {len(rows)} verified observations, USD {sum(row[-1] for row in rows)}")


if __name__ == "__main__":
    export()
