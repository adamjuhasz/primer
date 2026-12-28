"""Offline scorecards and read-alouds from local, private receipts."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations
import json
import math
import random
import re
from statistics import mean, median

from . import pages, judge, run


def spoken(page, tags=True, *, sparing=False):
    """Preview full delivery, plain text or a single marked change of voice."""
    parts = []
    remaining = 1 if sparing else len(page["lines"])
    for line in page["lines"]:
        cue = line["cue"]
        mark = cue in ("whispering", "excited", "sleepily") if sparing else cue != "natural"
        prefix = f"[{cue}] " if tags and mark and remaining else ""
        if prefix:
            remaining -= 1
        parts.append(prefix + line["text"])
    return " ".join(parts)


def story(by_id, split, case, variant, count):
    """Keep failed attempts in latency and cost even when the page was recovered."""
    book, calls = [], []
    for n in range(1, count + 1):
        name = f"{split}-{case}-{variant}-{n:02}"
        first = by_id[name]
        calls.append(first)
        try:
            page = pages.decode(first)
        except ValueError:
            retry = by_id[name + "-retry"]
            if retry["sha"] != first["sha"]:
                raise ValueError(f"Changed request for {name}")
            calls.append(retry)
            page = pages.decode(retry)
        book.append(page)
    return book, calls


def blind_packet(rows, split, variants, count, seed):
    """Return readable stories and a separate key. Shuffle independently per case."""
    by_id = {r["id"]: r for r in rows}
    order = random.Random(seed)
    packet, key = [], {}
    for case in pages.CASES[split]:
        names = list(variants)
        order.shuffle(names)
        key[case] = {}
        for index, variant in enumerate(names, 1):
            key[case][str(index)] = variant
            packet.append(f"\n## {case} / {index}\n")
            book, _ = story(by_id, split, case, variant, count)
            for n, page in enumerate(book, 1):
                packet.append(f"{n}. {spoken(page)}\n   Picture — {page['illustration']}")
    return "\n".join(packet), key


def stats(books, calls):
    flat = [p for book in books for p in book]
    counts = [len(spoken(p, False).split()) for p in flat]
    tagged = sum(line["cue"] != "natural" for p in flat for line in p["lines"])
    sparse = [spoken(p, sparing=True) for p in flat]
    elapsed = Counter()
    for r in calls:
        elapsed[r["id"].removesuffix("-retry")] += r["seconds"]
    latencies = sorted(elapsed.values())
    duplicates = 0
    for book in books:
        seen = set()
        for p in book:
            phrase = " ".join(re.findall(r"\w+", spoken(p, False).casefold()))
            duplicates += phrase in seen
            seen.add(phrase)
    memory = [p["memory"] for p in flat]
    props = calls[0]["request"]["response_format"]["json_schema"]["schema"]["properties"]
    specs = props["memory"]["properties"]
    hits = sum(any(len(v) == specs[k].get("maxLength") for k, v in m.items()) for m in memory)
    return dict(pages=len(flat), retried_pages=len(calls) - len(flat), duplicate_pages=duplicates,
                memory_at_schema_limit=hits if any("maxLength" in s for s in specs.values()) else None,
                silent_pages=sum(not any(c.isalpha() for c in spoken(p, False)) for p in flat),
                empty_summary=sum(not p["memory"]["story_so_far"] for p in flat),
                empty_goal=sum(not m["goal"] for m in memory) if "goal" in memory[0] else None,
                empty_thread=sum(not m["open_thread"] for m in memory) if "open_thread" in memory[0] else None,
                resting_pages=sum(not m["in_play"] for m in memory) if "in_play" in memory[0] else None,
                mean_words=round(mean(counts), 2), over_28=sum(x > 28 for x in counts),
                tagged_lines=tagged, mean_tagged_characters=round(mean(len(spoken(p)) for p in flat), 2),
                sparse_tags=sum(script.count("[") for script in sparse),
                mean_sparse_characters=round(mean(map(len, sparse)), 2),
                p50_seconds=round(median(latencies), 3),
                p95_seconds=latencies[math.ceil(0.95 * len(latencies)) - 1])


def score(rows, split, variants, count):
    by_id = {r["id"]: r for r in rows}
    cases = pages.CASES[split]
    result = {}
    for variant in variants:
        books, calls = [], []
        for case in cases:
            book, chain = story(by_id, split, case, variant, count)
            books.append(book)
            calls.extend(chain)
        result[variant] = stats(books, calls)
    scores = defaultdict(list)
    votes = defaultdict(Counter)
    pairs = []
    positions = Counter()
    for left, right in combinations(variants, 2):
        for case in cases:
            winners = []
            for a, b in ((left, right), (right, left)):
                item = by_id[f"judge-{split}-{case}-{a}-{b}-{count}"]
                verdict = judge.validate(json.loads(item["output"]))
                positions[verdict["winner"]] += 1
                scores[a].append(verdict["A"])
                scores[b].append(verdict["B"])
                winner = {"A": a, "B": b, "tie": "tie"}[verdict["winner"]]
                winners.append(winner)
                for name in (a, b):
                    votes[name]["tie" if winner == "tie" else "win" if winner == name else "loss"] += 1
            pairs.append(dict(case=case, first=left, second=right, decisions=winners))
    for name, ratings in scores.items():
        result[name].update({key: votes[name][key] for key in ("win", "tie", "loss")})
        paired = [p["decisions"] for p in pairs if name in (p["first"], p["second"])]
        result[name]["both_win"] = sum(a == b == name for a, b in paired)
        result[name]["both_loss"] = sum(a == b and a not in (name, "tie") for a, b in paired)
        result[name]["split_order"] = sum(a != b for a, b in paired)
        result[name]["dimensions"] = {k: round(mean(r[k] for r in ratings), 2) for k in judge.DIMENSIONS}
    agreed = sum(p["decisions"][0] == p["decisions"][1] for p in pairs)
    return dict(split=split, pages_per_story=count, variants=result, pairs=pairs,
                order_agreement=agreed, order_disagreement=len(pairs) - agreed, positions=dict(positions))


def expenses(rows):
    costs = Counter()
    counts = Counter()
    for row in rows:
        kind = "judge" if row["id"].startswith("judge-") else "writer"
        counts[kind] += 1
        costs[kind] += Decimal(row.get("cost", "0"))
    return dict(calls=len(rows), reported_usd=str(sum(costs.values())),
                counts=dict(counts), costs_usd={k: str(v) for k, v in costs.items()},
                unresolved=sum("cost" not in r for r in rows),
                outstanding_usd=str(sum(Decimal(r["reserved"]) for r in rows if "cost" not in r)),
                providers=dict(Counter(r.get("provider", "unknown") for r in rows)))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", type=run.slug, required=True)
    cli.add_argument("--split", choices=pages.CASES, default="dev")
    cli.add_argument("--variants", nargs="+", type=run.slug, default=[])
    cli.add_argument("--pages", type=int, default=8)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--read", choices=[case for split in pages.CASES.values() for case in split])
    mode.add_argument("--blind", type=int, metavar="SEED", help="Print shuffled stories for a second judge")
    mode.add_argument("--key", type=int, metavar="SEED", help="Reveal story IDs for that shuffle")
    mode.add_argument("--expenses", action="store_true", help="Whole-run charges even if a story failed")
    cli.add_argument("--memory", action="store_true", help="Include private story notes with --read")
    cli.add_argument("--sparing", action="store_true", help="Preview at most one expressive tag per page")
    args = cli.parse_args()
    if (args.memory or args.sparing) and not args.read:
        cli.error("--memory and --sparing require --read")
    if not args.expenses and not args.variants:
        cli.error("--variants is required for a story report")
    directory = run.RESULTS / args.run
    rows = [json.loads(p.read_text()) for p in sorted(directory.glob("call-*.json"))]
    if not rows or not 1 <= args.pages <= 24 or len(set(args.variants)) != len(args.variants):
        cli.error("Check run, page count and unique variant names")
    try:
        if args.expenses:
            print(json.dumps(expenses(rows), indent=2))
        elif args.blind is not None or args.key is not None:
            seed = args.key if args.key is not None else args.blind
            packet, key = blind_packet(rows, args.split, args.variants, args.pages, seed)
            print(packet if args.blind is not None else json.dumps(key, indent=2))
        elif args.read:
            by_id = {r["id"]: r for r in rows}
            for name in args.variants:
                print(name)
                book, _ = story(by_id, args.split, args.read, name, args.pages)
                for n, page in enumerate(book, 1):
                    print(n, spoken(page, sparing=args.sparing))
                    if args.memory:
                        print(json.dumps(page["memory"], ensure_ascii=False))
        else:
            report = score(rows, args.split, args.variants, args.pages)
            report["whole_run"] = expenses(rows)
            print(json.dumps(report, indent=2))
    except (KeyError, ValueError) as exc:
        cli.error(f"Missing or invalid receipt. Check --pages, --split and comparisons. {exc}")


if __name__ == "__main__":
    main()
