"""Offline preview by default. Use --live with a named, bounded run to spend credits."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from itertools import permutations
import os
from pathlib import Path
import re
import sys

from . import judge, pages, router

RESULTS = Path(__file__).resolve().parents[2] / "bench/results/story"


def slug(text):
    if text == "tie" or not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", text):
        raise argparse.ArgumentTypeError("Use a short lowercase name. 'tie' is reserved.")
    return text


def story(ledger, split, case, variant, count, *, retry_invalid=False, cached_only=False):
    prompt = (pages.HERE / "prompts" / f"{variant}.txt").read_text()
    start = pages.CASES[split][case]
    label = f"{split}-{case}-{variant}"
    book = []
    for n in range(1, count + 1):
        query = router.paid_body(pages.request(prompt, start, book))
        name = f"{label}-{n:02}"
        row = ledger.call(name, query, cached_only=cached_only)
        try:
            page = pages.decode(row)
        except ValueError:
            # Only a delivered, priced, unusable page qualifies. A missing or
            # ambiguous response never reaches this branch.
            if not cached_only:
                print(f"REJECTED {name}", flush=True)
            row = ledger.call(name + "-retry", query, cached_only=cached_only or not retry_invalid)
            page = pages.decode(row)
        book.append(page)
        if not cached_only:
            print(f"{label} {n} {row['provider']} {row['seconds']}", flush=True)
    return book


def compare(ledger, split, case, pair, count):
    books = [story(ledger, split, case, variant, count, cached_only=True) for variant in pair]
    label = f"judge-{split}-{case}-{'-'.join(pair)}-{count}"
    result = ledger.call(label, router.paid_body(judge.request(*books, days=split == "days"), judging=True))
    verdict = judge.validate(json.loads(result["output"]))
    print(f"{label} {verdict['winner']}", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", type=slug)
    cli.add_argument("--variants", type=slug, nargs="+", default=["baseline"])
    cli.add_argument("--split", choices=pages.CASES, default="dev")
    cli.add_argument("--pages", type=int, default=8)
    cli.add_argument("--workers", type=int, default=6)
    cli.add_argument("--compare", action="store_true", help="Judge every saved pair in both orders")
    cli.add_argument("--retry-invalid", action="store_true",
                     help="Allow one extra writer request for a priced, invalid page")
    cli.add_argument("--budget", help="USD limit for the entire named run")
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    if not 1 <= args.pages <= 24 or not 1 <= args.workers <= 12:
        cli.error("Expected 1-24 pages and 1-12 workers")
    if args.compare and args.retry_invalid:
        cli.error("--retry-invalid applies to writing only")
    if len(set(args.variants)) != len(args.variants) or (args.compare and len(args.variants) < 2):
        cli.error("Use distinct variants and at least two when comparing")
    for variant in args.variants:
        if not (pages.HERE / "prompts" / f"{variant}.txt").is_file():
            cli.error(f"Missing prompt {variant}")
    cases = pages.CASES[args.split]
    variants = list(permutations(args.variants, 2)) if args.compare else args.variants
    jobs = [(case, v) for case in cases for v in variants]
    calls = len(jobs) * (1 if args.compare else args.pages) * (2 if args.retry_invalid else 1)
    print("Maximum new calls", calls, "maximum reservation USD", calls * router.RESERVE)
    if not args.live:
        print("Offline preview. No calls made.")
        return
    if not (args.run and args.budget and os.environ.get("OPENROUTER_API_KEY")):
        cli.error("--live requires --run, --budget and OPENROUTER_API_KEY")
    router.api_key()
    os.umask(0o077)
    ledger = router.Ledger(RESULTS / args.run, args.budget)
    failures = 0
    with ThreadPoolExecutor(args.workers) as pool:
        options = {} if args.compare else {"retry_invalid": args.retry_invalid}
        pending = {pool.submit(compare if args.compare else story, ledger, args.split,
                               case, v, args.pages, **options): (case, v) for case, v in jobs}
        for result in as_completed(pending):
            try:
                result.result()
            except Exception as exc:
                failures += 1
                print("INCOMPLETE", pending[result], type(exc).__name__, file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
