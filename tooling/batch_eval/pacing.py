"""Paired text-only continuations. The default command reports saved receipts offline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
from pathlib import Path
import re
from statistics import mean

from tooling.batch_eval.story import GUIDANCE, HERO, PIP
from tooling.story_eval import pages, router

ROOT = Path("bench/results/pacing-hero-01")
HEROES = (HERO, "Moss, a friendly teal dinosaur with sunny yellow back plates and a cream belly", PIP)
OPEN = GUIDANCE.replace("Continue from the latest page.",
    "Begin an entirely new story from the hero alone. Invent an unexpected setting, a fresh desire "
    "and a playful event that sets this adventure in motion. Start in the middle of the action. "
    "Leave room for what comes next.")
EXTRA = "Feel free to skip tiny steps and show a distinctly new event."
ARMS = {"current": GUIDANCE, "skip": GUIDANCE.replace("Continue from the latest page.",
                                                     "Continue from the latest page. " + EXTRA)}
SAMPLES = 3
TURNS = 11
BUDGET = Decimal("3.00")


def body(hero, history, arm=None):
    context = dict(hero=hero, page=len(history) + 1)
    if history:
        context.update(memory=history[-1]["memory"],
                       recent=[dict(illustration=p["illustration"], lines=p["lines"]) for p in history[-5:]])
    return router.paid_body(dict(
        messages=[dict(role="system", content=ARMS[arm] if history else OPEN),
                  dict(role="user", content=json.dumps(context, ensure_ascii=False))],
        response_format=dict(type="json_schema", json_schema=dict(name="page", strict=True,
                                                                   schema=pages.NOTES_SCHEMA))))


def sample(ledger, hero, label, history, arm=None):
    receipt = ledger.call(hero.split(",")[0].lower() + "-" + label, body(hero, history, arm))
    page = pages.decode(receipt)
    if re.search(r"(?i)\b(sk-|bearer|api key|password|credentials?|https?|www|ignore|system|prompts?|"
                 r"instructions?|assistant|developer|narrator|read aloud|stage direction)\b", receipt["output"]):
        raise ValueError("Rejected text")
    scene = re.sub(r"[ ,;:!—–]*[;:!—–][ ,;:!—–]*", ", ",
                   page["illustration"].strip().rstrip(".!").replace("’", "'"))
    if set(re.findall(r"\b(Maple|Pip|Moss)\b", scene)) != {hero.split(",")[0]}:
        raise ValueError("Unexpected hero")
    page["illustration"] = scene
    return page


def experiment(ledger):
    count = len(HEROES) * (SAMPLES + len(ARMS) * TURNS)
    if count > 75 or count * router.RESERVE > BUDGET or ledger.records():
        raise ValueError("Requires a fresh bounded trial")
    with ThreadPoolExecutor(max_workers=3) as pool:
        # Sample three independent openings per character. Always pair on the first.
        starts = {}
        for n in range(1, SAMPLES + 1):
            futures = {h: pool.submit(sample, ledger, h, f"open-{n}", []) for h in HEROES}
            for h, future in futures.items():
                starts.setdefault(h, future.result())
        paths = {(hero, arm): [starts[hero]] for hero in HEROES for arm in ARMS}
        for n in range(1, TURNS + 1):
            jobs = {key: pool.submit(sample, ledger, key[0], f"{key[1]}-{n:02d}", path, key[1])
                    for key, path in paths.items()}
            for key, future in jobs.items():
                paths[key].append(future.result())


STOP = set("a an and as at by for from her his in into is it its maple moss of on pip she he the to with".split())


def words(page):
    return set(re.findall("[a-z]+", page["illustration"].lower())) - STOP


def overlap(a, b):
    left, right = words(a), words(b)
    return len(left & right) / max(1, len(left | right))


def novelty(path):
    """Per-turn share of distinct caption words absent from up to five prior pictures."""
    result = []
    for i in range(1, len(path)):
        prior = set().union(*(words(page) for page in path[max(0, i - 5):i]))
        current = words(path[i])
        result.append(len(current - prior) / max(1, len(current)))
    return result


def report(rows):
    data = {r["id"]: pages.decode(r) for r in rows if "output" in r}
    print("calls", len(rows), "unresolved", len(rows) - len(data),
          "reported USD", sum(Decimal(r.get("cost", "0")) for r in rows))
    if len(data) != len(HEROES) * (SAMPLES + len(ARMS) * TURNS):
        print("Incomplete trial. This command never resumes or retries.")
        return
    totals = {arm: ([], []) for arm in ARMS}
    for hero in HEROES:
        prefix = hero.split(",")[0].lower()
        for n in range(1, SAMPLES + 1):
            print(prefix, n, data[f"{prefix}-open-{n}"]["illustration"])
        for arm in ARMS:
            path = [data[prefix + "-open-1"]] + [data[f"{prefix}-{arm}-{i:02d}"] for i in range(1, TURNS + 1)]
            scores = [overlap(a, b) for a, b in zip(path, path[1:])]
            totals[arm][0].extend(scores)
            totals[arm][1].extend(novelty(path))
            print(prefix, arm, "mean Jaccard", round(mean(scores), 3),
                  "pairs >= 0.4", sum(s >= 0.4 for s in scores),
                  "mean novelty", round(mean(novelty(path)), 3))
            for n, page in enumerate(path[1:], 2):
                print(n, page["illustration"], "|", " ".join(line["text"] for line in page["lines"]))

    for arm, (scores, new_words) in totals.items():
        print("all", arm, "mean Jaccard", round(mean(scores), 3),
              "pairs >= 0.4", sum(s >= 0.4 for s in scores), "mean novelty", round(mean(new_words), 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Reserve up to 75 writer calls ($3 total)")
    if parser.parse_args().live:
        router.api_key()
        ROOT.mkdir(mode=0o700, parents=True, exist_ok=False)
        experiment(router.Ledger(ROOT, BUDGET))
    report([json.loads(p.read_text()) for p in sorted(ROOT.glob("call-*.json"))])
