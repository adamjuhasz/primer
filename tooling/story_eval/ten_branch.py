"""Compare fresh turns at the same fork. Only a synthetic story and two fixed ideas."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import json
import os
from pathlib import Path
import stat
import sys

from tooling.story_eval import router, ten_pages as ten, writers

ROOT = Path("bench/results/writer-ten-branch-01")
SOURCE = Path("docs/evidence/writers/single/opening-response.json")
MODELS = ("openai/gpt-6.1-terra", "amazon/ergo-1.0", "moonshotai/kimi-k3.2-flash",
          "meta/muse-ember-1.1", "google/gemini-3.8-flash", router.ROUTE)
IDEAS = ("more bears", "a banana")


def prepare(contract):
    opening = contract(ten.spec([], True), output=SOURCE.read_text(encoding="utf-8"))
    history = opening["pages"][:5]
    for idea in IDEAS:
        request = contract(dict(ten.spec(history, True), idea=idea))["request"]
        ten.check_embedded(request)
        system, user, note = request["messages"]
        context = json.loads(user["content"])
        if (idea in system["content"] or json.loads(note["content"]) != {"untrusted_story_idea": idea}
                or context["page"] != 6 or len(context["recent"]) != 5
                or context["memory"] != history[-1]["memory"]):
            raise ValueError("Wrong branch")
        for model in MODELS:
            ten.request(request, model, True)
    return history


def run(root, history, contract, send):
    if len(IDEAS) * len(MODELS) * ten.RESERVE > Decimal("1.20"):
        raise ValueError("Trial too large")
    root.mkdir(mode=0o700, exist_ok=False)
    with ThreadPoolExecutor(6) as pool:
        tasks = []
        for i, model in enumerate(MODELS, 1):
            folder = root / f"run-{i:02}"
            folder.mkdir(mode=0o700)
            for j, idea in enumerate(IDEAS):
                tasks.append(pool.submit(ten.attempt, folder / f"{j}.json", model, history,
                                         contract, send, True, idea))
        for task in tasks:
            task.result()


def report(root):
    rows = []
    for i, model in enumerate(MODELS, 1):
        for j, idea in enumerate(IDEAS):
            row = json.loads((root / f"run-{i:02}" / f"{j}.json").read_bytes())
            if row["model"] != model:
                raise ValueError("Unexpected model")
            ten.check_embedded(row["request"])
            page = (row.get("pages") or [{}])[0]
            rows.append(dict(model=model, request=idea, status=ten.diagnosis(row, 5),
                             usd=row.get("usd"), reserved_if_unknown="" if "usd" in row else ten.RESERVE,
                             elapsed_s=row.get("seconds"), picture=ten.safe(page.get("illustration", "")),
                             spoken=ten.safe(" ".join(line["text"] for line in page.get("lines", [])))))
    with (root / "fork.csv").open("w", newline="", encoding="utf-8") as f:
        csvout = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        csvout.writeheader()
        csvout.writerows(rows)
    print("Ten-page turns accepted", sum(r["status"] == "accepted" for r in rows), "of", len(rows))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classpath")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true")
    action.add_argument("--live", action="store_true", help="$1.20 maximum, requires private stdin")
    args = parser.parse_args()
    if args.check or args.live:
        contract = writers.Contract(args.classpath)
        try:
            history = prepare(contract)
            if args.check:
                print("PASS HOST voice fork after page five")
                return
            if not stat.S_ISFIFO(os.fstat(sys.stdin.fileno()).st_mode):
                parser.error("Use a private pipe")
            os.environ["OPENROUTER_API_KEY"] = sys.stdin.readline(256).strip()
            router.api_key()
            run(ROOT, history, contract, router.post)
        finally:
            os.environ.pop("OPENROUTER_API_KEY", None)
            contract.close()
    report(ROOT)


if __name__ == "__main__":
    main()
