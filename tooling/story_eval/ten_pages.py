"""Opt-in text-only trial. Two ten-page responses per writer, no retries."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

from tooling.story_eval import router, writers
from tooling.story_eval.pages import CUES

ROOT = Path("bench/results/writer-ten-01")
MODELS = ("openai/gpt-6.1-terra", router.ROUTE, "meta/muse-glimmer-1.5",
          "mistralai/mistral-5-flash", "google/gemini-3.5-flash-lite")
FINAL_ROOT = Path("bench/results/writer-ten-final-01")
RHYTHM_ROOT = Path("bench/results/writer-ten-rhythm-01")
VARIATION_ROOT = Path("bench/results/writer-ten-variation-01")
RHYTHM_MODELS = MODELS + ("openai/gpt-6-luna", "minimax/minimax-m4", "meta/muse-ember-1.1",
                          "anthropic/claude-haiku-5.5", "z-ai/glm-5.3-flashx")
BOTH_ROOT = Path("bench/results/writer-ten-both-01")
EXTENDED_ROOT = Path("bench/results/writer-ten-extended-01")
EXTENDED_MODELS = tuple(m for m in writers.MODELS if m not in RHYTHM_MODELS)
RHYTHM_LIMIT = Decimal("2.00")
RESERVE = Decimal("0.10")
LIMIT = Decimal("1.00")
MAX_TOKENS = 12000


def spec(history, rhythm=False):
    return dict(batch=True, rhythm=rhythm, history=history, hero="Moss", openings=[], retry=False)


def check_embedded(template):
    schema = template["response_format"]["json_schema"]["schema"]
    system = template["messages"][0]
    if system["role"] != "system" or json.loads(system["content"].rsplit("\n", 1)[-1]) != schema:
        raise ValueError("Embedded and API schemas must match")


def request(template, model, rhythm=False):
    if model not in (writers.MODELS if rhythm else MODELS):
        raise ValueError("Unapproved model")
    # Keep the reader's actual guidance. Apply the same comparison price caps,
    # provider restrictions and model-specific temperature handling as writers.
    data = json.loads(writers.request(dict(template, temperature=0.9), model))
    schema = data["response_format"]["json_schema"]
    pages = schema["schema"]["properties"]["pages"]
    if not schema["strict"] or pages["minItems"] != 10 or pages["maxItems"] != 10:
        raise ValueError("Expected ten pages")
    if rhythm:
        lines = pages["items"]["properties"]["lines"]
        if ("minItems" in lines or "maxItems" in lines or
                "maxLength" in lines["items"]["properties"]["text"]):
            raise ValueError("Prescribed lines")
    reasoning = data.get("reasoning") or {}
    if (reasoning.get("effort") != "low" or reasoning.get("exclude") is not True or
            data["provider"].get("require_parameters") is not True):
        raise ValueError("Expected required low reasoning with reasoning excluded")
    if model == "google/gemini-3.8-flash":
        data["service_tier"] = "flex"
    data["max_tokens"] = MAX_TOKENS
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    if len(raw) > 12000 or data["provider"]["max_price"] != dict(prompt=1, completion=5, request=0):
        raise ValueError("Unsafe request")
    return raw


def attempt(path, model, history, contract, send, rhythm=False, idea=None):
    turn = spec(history, rhythm)
    if idea is not None:
        turn["idea"] = idea
    template = contract(turn)["request"]
    if path.parent.parent == BOTH_ROOT or idea is not None:
        check_embedded(template)
    raw = request(template, model, rhythm)
    row = dict(model=model, reserved=str(RESERVE), sha=hashlib.sha256(raw).hexdigest(),
               request=json.loads(raw))
    with path.open("xb"):
        pass
    router.write(path, row)
    start = time.perf_counter()
    try:
        msg = send(raw)
        row["http"] = round(time.perf_counter() - start, 5)
        output = writers.check_reply(row, msg, upstream=True, limit=RESERVE)
        if not isinstance(output, str) or len(output.encode()) > 131072 or "sk-or-" in output.lower():
            raise ValueError("Unsafe output")
        row["output"] = output
        result = contract(turn, output=output)
        if "pages" in result and len(result["pages"]) == 10 and not row.get("truncated"):
            if rhythm:
                if len(result["speech"]) != 10:
                    raise ValueError("Missing read-aloud")
                row["speech"] = result["speech"]
            row["pages"] = result["pages"]
        else:
            row["rejected"] = True
            row["diagnosis"] = {key: result[key] for key in ("malformed", "count", "invalid", "repeated",
                                                              "wrongHero") if key in result}
    except Exception as exc:
        if str(exc) == "Upstream price exceeds Terra":
            row["price_guard"] = True
        row["error"] = str(exc) if re.fullmatch("HTTP [45][0-9][0-9]", str(exc)) else type(exc).__name__
    row["seconds"] = round(time.perf_counter() - start, 5)
    router.write(path, row)
    return row


def trial(folder, model, contract, send, rhythm=False):
    folder.mkdir(mode=0o700)
    history = []
    for name in ("opening", "continuation"):
        row = attempt(folder / (name + ".json"), model, history, contract, send, rhythm)
        print(model, name, row.get("error") or ("accepted" if "pages" in row else "rejected"),
              row["seconds"], "s", row.get("usd", "unresolved"), "USD", flush=True)
        if "pages" not in row:
            return
        history = row["pages"]


def roster(root, rhythm):
    if root == BOTH_ROOT and rhythm:
        return writers.MODELS
    if root == EXTENDED_ROOT and rhythm:
        return EXTENDED_MODELS
    return RHYTHM_MODELS if rhythm else MODELS


def run(root, contract, send, rhythm=False):
    models, limit = roster(root, rhythm), RHYTHM_LIMIT if rhythm else LIMIT
    if root == BOTH_ROOT:
        limit = Decimal("3.60")
    if len(set(models)) != len(models) or 2 * len(models) * RESERVE > limit or MAX_TOKENS > 12000:
        raise ValueError("Invalid trial limits")
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    with ThreadPoolExecutor(len(models)) as pool:
        jobs = [pool.submit(trial, root / f"run-{i:02}", model, contract, send, rhythm)
                for i, model in enumerate(models, 1)]
        for job in jobs:
            job.result()


def safe(text):
    if not isinstance(text, str) or re.search(
            r"(?i)sk-or-|bearer\s|api[_ -]?key|https?://|[\x00-\x1f]", text):
        raise ValueError("Unsafe export")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def diagnosis(row, offset):
    if "error" in row:
        return "error"
    if row.get("truncated"):
        return "truncated"
    if "pages" in row:
        return "accepted"
    if not row.get("rejected"):
        return "pending"
    details = row["diagnosis"]
    if details.get("malformed"):
        return "malformed"
    if details.get("count") != 10:
        return "wrong count"
    reasons = [f"{key} " + " ".join(str(offset + n) for n in details[key])
               for key in ("invalid", "repeated", "wrongHero") if details.get(key)]
    return " / ".join(reasons) or "batch rejected"


def word_count(text):
    return len(re.findall(r"[A-Za-z]+(?:['’][A-Za-z]+)*", text))


def raw_pages(row):
    if "pages" in row:
        return row["pages"]
    try:
        body = json.loads(row.get("output", ""))
    except (ValueError, RecursionError):
        return []
    pages = body.get("pages") if isinstance(body, dict) else None
    return pages if isinstance(pages, list) else []


def describe(rows):
    """Only counts and known cues leave rejected responses. Measure adjacent lines within pages."""
    sizes, words, line_words = [], [], []
    cues = Counter()
    skipped = questions = question_pages = question_endings = same = pairs = 0
    for row in rows:
        for page in raw_pages(row):
            lines = page.get("lines") if isinstance(page, dict) else None
            if not isinstance(lines, list) or not all(
                    isinstance(line, dict) and isinstance(line.get("text"), str) for line in lines):
                skipped += 1
                continue
            sizes.append(len(lines))
            text = " ".join(line["text"] for line in lines)
            words.append(word_count(text))
            questions += text.count("?")
            question_pages += "?" in text
            question_endings += text.rstrip(' ”’"\'').endswith("?")
            previous = None
            for line in lines:
                line_words.append(word_count(line["text"]))
                cue = line.get("cue")
                if cue not in CUES:
                    cue = None
                cues[cue or "other"] += 1
                if previous and cue:
                    pairs += 1
                    same += previous == cue
                previous = cue

    def distribution(values):
        return dict(total=sum(values), min=min(values, default=None), max=max(values, default=None),
                    mean=round(sum(values)/len(values), 3) if values else None)

    return dict(batches=len(rows), measured_pages=len(sizes), skipped_pages=skipped,
                lines_per_page=distribution(sizes), line_count_histogram=dict(Counter(sizes)),
                words_per_page=distribution(words), words_per_line=distribution(line_words),
                question_marks=questions, pages_with_question=question_pages,
                pages_ending_question=question_endings, cue_counts=dict(cues),
                adjacent_cue_pairs_within_page=pairs, same_cue_pairs_within_page=same)


def report(root, rhythm=False):
    calls, pages, lines, analytics = [], [], [], {}
    charges, unresolved = Decimal(0), Decimal(0)
    for i, model in enumerate(roster(root, rhythm), 1):
        groups = {"accepted": [], "rejected": []}
        for offset, name in ((0, "opening"), (10, "continuation")):
            path = root / f"run-{i:02}" / (name + ".json")
            if not path.exists():
                continue
            row = json.loads(path.read_text())
            if row["model"] != model:
                raise ValueError("Unexpected receipt")
            usd = Decimal(row["usd"]) if "usd" in row else None
            if usd is None:
                unresolved += RESERVE
            else:
                charges += usd
            accepted = row.get("pages", [])
            calls.append(dict(model=model, batch=name, status=diagnosis(row, offset),
                              accepted=len(accepted), usd=usd, http_s=row.get("http"),
                              elapsed_s=row.get("seconds"), usd_per_page=usd/10 if accepted else None,
                              elapsed_s_per_page=round(row["seconds"]/10, 6) if accepted else None))
            if accepted:
                groups["accepted"].append(row)
            elif row.get("rejected") or "output" in row:
                groups["rejected"].append(row)
            for n, page in enumerate(accepted, offset+1):
                if rhythm:
                    text = " ".join(line["text"] for line in page["lines"])
                    pages.append(dict(model=model, page=n, illustration=safe(page["illustration"]),
                                      line_count=len(page["lines"]), spoken_words=word_count(text),
                                      narration=safe(text), speech=safe(row["speech"][n-offset-1])))
                    for i_line, line in enumerate(page["lines"], 1):
                        lines.append(dict(model=model, page=n, line=i_line, cue=safe(line["cue"]),
                                          text=safe(line["text"])))
                    continue
                first, last = page["lines"]
                pages.append(dict(model=model, page=n, illustration=safe(page["illustration"]),
                                  line1=safe(first["text"]), line2=safe(last["text"])))
        if rhythm:
            analytics[model] = {key: describe(rows) for key, rows in groups.items()}
    if not calls:
        raise ValueError("No receipts")
    page_fields = ["model", "page", "illustration", "line1", "line2"]
    tables = [("calls.csv", calls, list(calls[0]))]
    if rhythm:
        page_fields = ["model", "page", "illustration", "line_count", "spoken_words", "narration", "speech"]
        tables.append(("lines.csv", lines, ["model", "page", "line", "cue", "text"]))
        router.write(root / "analytics.json", analytics)
    tables.append(("pages.csv", pages, page_fields))
    for filename, rows, fields in tables:
        with (root / filename).open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print("Reported USD", charges, "unresolved maximum", unresolved, "accepted pages", len(pages))


def revalidate(root, contract):
    """Replay original output with its actual prior pages. Never regenerate a missing turn."""
    rows = []
    for i, model in enumerate(RHYTHM_MODELS, 1):
        history = []
        for offset, name in ((0, "opening"), (10, "continuation")):
            path = root / f"run-{i:02}" / (name + ".json")
            if not path.exists():
                continue
            row = json.loads(path.read_text())
            if row["model"] != model or len(history) != offset:
                raise ValueError("Unexpected receipt or missing original history")
            original = diagnosis(row, offset)
            latest = "not replayed"
            changes = []
            if original not in ("error", "truncated", "pending") and "output" in row:
                result = contract(spec(history, True), output=row["output"])
                if "pages" in result:
                    latest = "accepted"
                    # Compare saved canonical pictures where available. For rejected output
                    # compare the raw pictures except for the usual terminal period.
                    baseline = raw_pages(row)
                    changes = [str(n) for n, (before, after) in enumerate(
                        zip(baseline, result["pages"]), offset + 1)
                        if before["illustration"].strip().removesuffix(".") != after["illustration"]]
                else:
                    latest = diagnosis(dict(rejected=True, diagnosis=result), offset)
            rows.append(dict(model=model, batch=name, original=original, replay=latest,
                             changed_beyond_final_period=" ".join(changes)))
            history = row.get("pages", [])
    if not rows:
        raise ValueError("No receipts")
    path = root / "revalidation.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("HOST replay", path, "original accepted", sum(r["original"] == "accepted" for r in rows),
          "replay accepted", sum(r["replay"] == "accepted" for r in rows), "of", len(rows))


def smoke(contract, rhythm=False):
    history = []
    for words in ("hat boat flower pear kite bun rain sock star feather",
                  "bell leaf nest frog turtle puddle plum picnic snail moon"):
        turn = spec(history, rhythm)
        template = contract(turn)["request"]
        check_embedded(template)
        for model in (writers.MODELS if rhythm else MODELS):
            request(template, model, rhythm)
        pages = [dict(illustration=f"Moss finds a little {word} beside the pond",
                      lines=[dict(text="Hello!", cue="warmly"), dict(text=f"A {word}!", cue="natural")],
                      memory=dict(story_so_far=f"Moss found a {word}.", remember="", in_play=""))
                 for word in words.split()]
        if rhythm:
            pages[0]["lines"].pop(0)
            pages[2]["lines"].append(dict(text="Can you see it?", cue="whispering"))
            pages[5]["lines"][0]["text"] = "Under the great big leaf, " * 5 + "what is this?"
        result = contract(turn, output=json.dumps(dict(pages=pages)))
        if rhythm and not result["speech"][2].endswith("[whispering] Can you see it?"):
            raise ValueError("Missing Kotlin narration")
        if result.get("pages") != pages:
            raise ValueError("Kotlin rejected valid batch fixture")
        pages[3] = {}
        pages[6] = pages[1]
        rejected = contract(turn, output=json.dumps(dict(pages=pages)))
        if "pages" in rejected or rejected.get("invalid") != [4] or rejected.get("repeated") != [7]:
            raise ValueError("Kotlin rejected-page check failed")
        history = result["pages"]
    print("PASS HOST opening, continuation, invalid and repeated page checks")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classpath")
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--rhythm", action="store_true", help="Report the earlier variable narration trial")
    trial.add_argument("--variation", action="store_true", help="Report the earlier variation trial")
    trial.add_argument("--final", action="store_true", help="Run or report the final reader schema")
    trial.add_argument("--extended", action="store_true", help="Same schema with the eight additional writers")
    trial.add_argument("--both", action="store_true", help="Schema in both system prompt and API across 18 writers")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--live", action="store_true", help="Requires a private stdin pipe, $3.60 comparison ceiling")
    action.add_argument("--check", action="store_true", help="Exercise real Kotlin validation offline")
    action.add_argument("--revalidate", action="store_true", help="Replay saved --rhythm outputs offline")
    args = parser.parse_args()
    root = FINAL_ROOT if args.final else VARIATION_ROOT if args.variation else RHYTHM_ROOT if args.rhythm else ROOT
    if args.extended:
        root = EXTENDED_ROOT
    if args.both:
        root = BOTH_ROOT
    if args.live and not args.both:
        parser.error("Older trials are report only. Use --both for a new trial.")
    if args.revalidate and not args.rhythm:
        parser.error("Only --rhythm receipts can be revalidated.")
    if args.live or args.check or args.revalidate:
        if not args.classpath:
            parser.error("Need --classpath")
        bridge = writers.Contract(args.classpath)
        try:
            if args.revalidate:
                return revalidate(RHYTHM_ROOT, bridge)
            smoke(bridge, root != ROOT)
            if args.live:
                if not stat.S_ISFIFO(os.fstat(sys.stdin.fileno()).st_mode):
                    parser.error("Use a private pipe on stdin")
                os.environ["OPENROUTER_API_KEY"] = sys.stdin.readline(256).strip()
                router.api_key()
                run(root, bridge, router.post, rhythm=True)
        finally:
            os.environ.pop("OPENROUTER_API_KEY", None)
            bridge.close()
    if not args.check:
        report(root, root != ROOT)


if __name__ == "__main__":
    main()
