"""Compare both schema placements from saved, synthetic HOST receipts only."""
from collections import defaultdict
import csv
from decimal import Decimal
import json
from pathlib import Path
import statistics

from tooling.story_eval import ten_pages as ten, ten_voice, writers

TRIALS = {"api": (ten.FINAL_ROOT, ten.EXTENDED_ROOT), "both": (ten.BOTH_ROOT,)}


def summarize(model, calls, clips):
    usable = sum(len(row.get("pages", [])) for row in calls)
    if len(clips) != usable:
        raise ValueError("Missing narration measurement")
    billed = sum(Decimal(row["usd"]) for row in calls if "usd" in row)
    reserve = sum(ten.RESERVE for row in calls if "usd" not in row)
    text_unit = billed / usable if usable else None
    total_unit = None
    if usable and not reserve:
        total_unit = text_unit + ten_voice.KLEIN + statistics.mean(Decimal(r["voice_est_usd"]) for r in clips)
    lengths = [float(c["duration_s"]) for c in clips]
    return dict(model=model, pages=usable, opening_s=calls[0]["seconds"],
                continuation_s=calls[1]["seconds"] if len(calls) > 1 else "",
                result=ten.diagnosis(calls[-1], 10 if len(calls) == 2 else 0),
                writer_total_usd=billed, unresolved_max_usd=reserve,
                writer_per_usable_usd=text_unit, full_page_est_usd=total_unit,
                spoken_mean_s=round(statistics.mean(lengths), 3) if lengths else "",
                spoken_max_s=max(lengths) if lengths else "",
                lines_min=min((int(c["lines"]) for c in clips), default=""),
                lines_max=max((int(c["lines"]) for c in clips), default=""))


def comparison():
    output = []
    control = None
    for variant, sources in TRIALS.items():
        seen = set()
        for src in sources:
            clips = defaultdict(list)
            with src.with_name(src.name + "-voice").joinpath("durations.csv").open() as file:
                for clip in csv.DictReader(file):
                    clips[clip["model"]].append(clip)
            for i, model in enumerate(ten.roster(src, True), 1):
                folder = src / f"run-{i:02}"
                rows = [json.loads(file.read_bytes()) for file in
                        (folder / "opening.json", folder / "continuation.json") if file.exists()]
                if not rows or (len(rows) == 2) != ("pages" in rows[0]) or model in seen:
                    raise ValueError("Incomplete or repeated trial")
                seen.add(model)
                for row in rows:
                    req = row["request"]
                    if variant == "both":
                        ten.check_embedded(req)
                    if control is None:
                        control = req["response_format"]
                    if (row["model"] != model or req["model"] != model or req["response_format"] != control
                            or not control["json_schema"]["strict"] or not req["provider"]["require_parameters"]
                            or req["reasoning"] != {"effort": "low", "exclude": True}):
                        raise ValueError("Drift in measured request")
                output.append(dict(schema_location=variant, **summarize(model, rows, clips[model])))
        if seen != set(writers.MODELS):
            raise ValueError("Missing writer")
    return output


if __name__ == "__main__":
    data = comparison()
    path = Path("bench/results/writer-ten-both-01/comparison.csv")
    with path.open("w", newline="", encoding="utf-8") as f:
        table = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(data)
    print(path, len(data), "verified writer trials")
