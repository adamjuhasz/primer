"""Offline roll-up of matched writer, media, blind review and long-story results."""
import csv
from decimal import Decimal as D
import json
from pathlib import Path
from statistics import mean
import sys

from tooling.story_eval import writers as w, writer_timing as timing, writer_endurance as long
from tooling.story_eval import writer_panel as panel, media_trial as media

OUT = Path("bench/results/writer-report")
ZERO = D("0")


def read(file):
    with file.open() as stream:
        return list(csv.DictReader(stream))


def save(dest, rows):
    with dest.open("w") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (f"{v:.12f}" if isinstance(v, D) else round(v, 6)
                                 if isinstance(v, float) else v) for k, v in row.items()})


def trials(root):
    with (root / "pages.csv").open() as file:
        rows = timing.read_pages(file)
    return {m: timing.summary(m, records, *timing.media()) for m, records in rows.items()}


def examples(folder, name):
    values = []
    for f in sorted((folder / "blind").glob("*.json")):
        model = json.loads(next((folder / f.stem).glob("*.json")).read_text())["model"]
        for p in json.loads(f.read_text()):
            values.append(dict(model=model, code=f.stem, story=p["story"], page=p["turn"], idea=p["idea"],
                               illustration=p["illustration"], line1=p["lines"][0]["text"],
                               cue1=p["lines"][0]["cue"], line2=p["lines"][1]["text"],
                               cue2=p["lines"][1]["cue"], **{k: v.strip() for k, v in p["memory"].items()}))
    save(OUT / f"{name}-stories.csv", sorted(values, key=lambda r: (r["code"], r["story"], r["page"])))


def reviews(folder, name):
    results = {}
    notes = []
    for r in read(folder / "panel/scores.csv"):
        results[r["model"]] = r
        for j, index in panel.JUDGES.items():
            row = json.loads((folder / "panel" / f"{r['code']}-{index}.json").read_text())
            if row["model"] != j:
                raise ValueError("Changed judge")
            notes.append(dict(writer=r["model"], code=r["code"], judge=j, **row["rating"]))
    save(OUT / f"{name}-reviews.csv", notes)
    return results


def paid(root, pattern):
    rows = [json.loads(p.read_text()) for p in sorted(root.glob(pattern))]
    if any("reserved" not in r or ("error" not in r and ("seconds" not in r or "usd" not in r)) for r in rows):
        raise ValueError("Unfinished requests")
    return dict(calls=len(rows), reported=sum(D(r["usd"]) for r in rows if "usd" in r),
                upstream=sum(D(r.get("upstream_usd", "0")) for r in rows),
                uncertain=sum(D(r["reserved"]) for r in rows if "usd" not in r))


def cold(rows):
    # Failed writer charges still count. Never turn an unfinished page into a fast response.
    ok = [r for r in rows if r["status"] == "complete"]
    result = dict(live_pages=len(ok), live_attempts=len(rows))
    if ok:
        for col in ("wall_s", "writer_s", "image_s", "speech_s"):
            result["live_" + col] = mean(float(r[col]) for r in ok)
        books = sum(D(r[k] or "0") for k in ("writer_usd", "image_usd", "speech_estimate_usd") for r in rows)
        result["live_cost_usd"] = books / len(ok)
    return result


def language(folder, label):
    rows = read(folder / f"{label}-stories.csv")
    result = []
    for model in sorted(set(r["model"] for r in rows)):
        selected = [r for r in rows if r["model"] == model]
        words = [r["line1"] + " " + r["line2"] for r in selected]
        result.append(dict(prompt=label, model=model, pages=len(selected),
                           questions=sum("?" in line for line in words),
                           words_per_page=mean(len(line.split()) for line in words),
                           boat_briefs=sum("boat" in r["illustration"].lower() for r in selected)))
    return result


def report():
    OUT.mkdir(mode=0o700, exist_ok=True)
    base, craft, picnic = trials(w.ROOT), trials(w.CRAFT), trials(long.ROOT)
    old = reviews(w.ROOT, "original")
    scores = reviews(w.CRAFT, "craft")
    for folder, name in ((w.ROOT, "original"), (w.CRAFT, "craft"), (long.ROOT, "picnic")):
        examples(folder, name)
        print(name, paid(folder, "W*/*.json"))
        if folder != long.ROOT:
            print(name, "judging", paid(folder, "panel/*.json"))
    live = read(media.ROOT / "pages.csv")
    print("media writer", paid(media.ROOT, "P*/writer-*.json"))
    print("media", {k: sum(D(r[k] or "0") for r in live) for k in
                    ("writer_usd", "image_usd", "speech_estimate_usd", "unresolved_usd")})
    table = []
    for m in w.MODELS:
        row = {key: craft[m].get(key) for key in timing.COLUMNS}
        row["original_score"] = old.get(m, {}).get("mean")
        row["craft_score"] = scores.get(m, {}).get("mean")
        row["original_accepted"] = base[m]["accepted"]
        row["picnic_accepted"] = picnic.get(m, {}).get("accepted")
        row["writer_trial_usd"] = sum(data[m]["writer_usd"] for data in (base, craft, picnic) if m in data)
        row.update(cold([r for r in live if r["model"] == m]))
        table.append(row)
    save(OUT / "comparison.csv", table)
    labels = ["original", "craft", "picnic"]
    if (w.PLAY / "panel/scores.csv").is_file():
        examples(w.PLAY, "play")
        reviews(w.PLAY, "play")
        labels.append("play")
        print("play", paid(w.PLAY, "W*/*.json"))
        print("play judging", paid(w.PLAY, "panel/*.json"))
    save(OUT / "language.csv", [r for label in labels for r in language(OUT, label)])
    pairs = [(float(old[m]["mean"]), float(scores[m]["mean"])) for m in scores.keys() & old.keys()]
    print("paired", len(pairs), "improved", sum(b > a for a, b in pairs),
          "original and craft", *(round(mean(xs), 3) for xs in zip(*pairs)))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit("Offline report takes no arguments")
    report()
