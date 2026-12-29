"""Matched synthetic writing trials through the Android reader's real page contract."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import time

from tooling.batch_eval.story import OPENING, PIP_OPENING
from tooling.story_eval import router

ROOT = Path("bench/results/writers-01")
CRAFT = Path("bench/results/writers-02")
PLAY = Path("bench/results/writers-03")
INVITATION = ("\nMake it a book we'd want to read a hundred times. Let the picture tell us something "
              "the words leave out. What would make a three-year-old lean in for the next page?")
PLAY_NOTE = ("\nEven a tiny choice can change the game. Follow what it sets in motion. "
             "Let a game go when it's played out. Trust the child to notice without always asking a question.")
FINALISTS = ("openai/gpt-6.1-terra", "meta/muse-glimmer-1.5", router.ROUTE,
             "minimax/minimax-m4", "mistralai/mistral-5-flash")
MODELS = (
    "meta/muse-glimmer-1.5", "openai/gpt-6.1-terra", "google/gemini-3.8-flash",
    router.ROUTE, "anthropic/claude-haiku-5.5", "moonshotai/kimi-k3.2-flash",
    "meta/muse-ember-1.1", "openai/gpt-6-luna", "google/gemini-3.5-flash-lite",
    "deepseek/deepseek-v4-pro", "minimax/minimax-m4", "mistralai/mistral-5-flash",
    "qwen/qwen4-35b-a3b", "z-ai/glm-5.3-flashx", "amazon/ergo-1.0",
    "xiaomi/mimo-v2.6-pro", "tencent/hy4", "stepfun/step-5",
)
NOTEMP = {"openai/gpt-6.1-terra", "openai/gpt-6-luna", "anthropic/claude-haiku-5.5", "mistralai/mistral-5-flash"}
CASES = {"river": (11, "Maple", OPENING), "sound": (6, "Pip", PIP_OPENING),
         **{f"seed{i}": (1, hero, None) for i, hero in enumerate(("Moss", "Maple", "Pip", "Moss"), 1)}}
IDEAS = {("river", 5): "more bears", ("river", 9): "a dinosaur", ("sound", 3): "a banana"}
MAX_PAGES = sum(n for n, _, _ in CASES.values())
MAX_COST = Decimal("0.04")
LIMIT = Decimal("30.24")
MAX_PRICE = dict(prompt=1, completion=5, request=0)


class Contract:
    """One local JVM and a short lock around each request plan or validation."""
    def __init__(self, cp):
        self.lock = threading.Lock()
        self.proc = subprocess.Popen(["java", "-cp", cp, "WriterContract"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, encoding="utf-8",
                                     env={k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"})

    def __call__(self, page, **extra):
        with self.lock:
            self.proc.stdin.write(json.dumps(dict(page, **extra), ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
            return json.loads(self.proc.stdout.readline())

    def close(self):
        self.proc.stdin.close()
        if self.proc.wait(timeout=10):
            raise RuntimeError("Writer validator stopped")
        self.proc.stdout.close()


def request(template, model, craft=False):
    if model not in MODELS:
        raise ValueError("Unknown writer")
    data = dict(template, model=model, max_tokens=4096,
                provider=dict(data_collection="deny", require_parameters=True, max_price=MAX_PRICE))
    if model in NOTEMP:
        data.pop("temperature", None)
    if craft:
        data["messages"] = [dict(msg) for msg in template["messages"]]
        data["messages"][0]["content"] += INVITATION
        if model == "google/gemini-3.8-flash":
            data["service_tier"] = "flex"
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    if len(raw) > 12000 or b"sk-or-" in raw or data["response_format"]["type"] != "json_schema":
        raise ValueError("Unsafe or oversized input")
    return raw


def check_reply(row, msg, upstream=False, limit=MAX_COST):
    served = msg["model"]
    usage = msg["usage"]
    cost = Decimal(str(usage["cost"]))
    if not cost.is_finite() or cost < 0:
        raise ValueError("Invalid charge")
    row["router_usd"] = str(cost)
    if usage.get("is_byok"):
        if not upstream:
            raise ValueError("Original comparison accepts direct charges only")
        details = usage["cost_details"]
        own = Decimal(str(details["upstream_inference_cost"]))
        if not own.is_finite() or own < 0:
            raise ValueError("Unknown upstream charge")
        row["upstream_usd"] = str(own)
        cost += own
    row.update(usd=str(cost), served=served, provider=msg.get("provider"),
               tokens=usage.get("completion_tokens"), input_tokens=usage.get("prompt_tokens"),
               reasoning_tokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"))
    if cost > limit or served not in (row["model"], row["model"].split(":")[0]):
        raise ValueError("Wrong model or over budget")
    if usage.get("is_byok"):
        for side, key, limit in (("prompt", "prompt_tokens", 1), ("completions", "completion_tokens", 5)):
            actual = Decimal(str(details["upstream_inference_" + side + "_cost"]))
            if actual > Decimal(usage[key]) * limit / 1_000_000 + Decimal("0.00000001"):
                raise ValueError("Upstream price exceeds Terra")
    choice, = msg["choices"]
    body = choice["message"]
    if (msg.get("error") or choice.get("error") or body.get("refusal") or body.get("tool_calls")
            or body.get("function_call") or choice["finish_reason"] not in ("stop", "length")):
        raise ValueError("Unexpected response")
    if choice["finish_reason"] == "length":
        row["truncated"] = True
        return ""
    return body.get("content") or ""


def attempt(path, model, spec, contract, send=router.post, craft=False):
    raw = request(contract(spec)["request"], model, craft)
    row = dict(model=model, sha=hashlib.sha256(raw).hexdigest(), reserved=str(MAX_COST),
               request=json.loads(raw))
    # A fresh output folder per run and exclusive receipts for each bounded slot.
    with path.open("xb"):
        pass
    router.write(path, row)
    start = time.perf_counter()
    try:
        msg = send(raw)
        row["http"] = round(time.perf_counter() - start, 5)
        output = check_reply(row, msg, upstream=craft)
        if not isinstance(output, str):
            raise ValueError("Unexpected content type")
        row["output"] = output
        result = contract(spec, output=output)
        if "page" in result:
            row.update(page=result["page"], speech=result["speech"])
        else:
            row["rejected"] = True
    except Exception as exc:
        # No exception text from a provider is retained. Never repeat an uncertain call.
        status = str(exc)
        row["error"] = status if status in {"HTTP " + str(i) for i in range(400, 600)} else type(exc).__name__
    row["seconds"] = round(time.perf_counter() - start, 5)
    router.write(path, row)
    return row


def trial(folder, model, contract, send=router.post, cases=CASES, craft=False, ideas=IDEAS):
    folder.mkdir(mode=0o700)
    openings = []
    for story, (n, hero, seed) in cases.items():
        path = [seed] if seed else []
        for i in range(1, n+1):
            spec = dict(history=path, hero=hero, openings=openings)
            if (story, i) in ideas:
                spec["idea"] = ideas[story, i]
            for retry in (False, True):
                name = f"{story}-{i:02}-{int(retry)}"
                row = attempt(folder / (name + ".json"), model, dict(spec, retry=retry), contract, send, craft)
                if "error" in row:
                    print(folder.name, name, row["error"], row.get("served", ""), flush=True)
                    return
                if "page" in row:
                    path.append(row["page"])
                    if seed is None:
                        openings.append(row["page"]["illustration"])
                    break
            else:
                print(folder.name, "stopped story", story, i, flush=True)
                break
        print(folder.name, story, len(path)-int(bool(seed)), flush=True)


def playful(contract):
    """Trial variant. Reuse exactly the reader's output checks, input history and blind rubric."""
    def with_note(spec, **extra):
        response = contract(spec, **extra)
        if "output" not in extra:
            response["request"]["messages"][0]["content"] += PLAY_NOTE
        return response
    return with_note


def live(root, contract):
    if root not in (CRAFT, PLAY):
        raise ValueError("Use --craft or --play for the metered trial with linked provider charges")
    models = FINALISTS if root == PLAY else MODELS
    limit = Decimal("8.40") if root == PLAY else LIMIT
    if (2 * len(models) * MAX_PAGES * MAX_COST > limit or len(set(models)) != len(models)
            or not set(models) <= set(MODELS)):
        raise ValueError("Over budget")
    if root == PLAY:
        contract = playful(contract)
    os.environ["OPENROUTER_API_KEY"] = sys.stdin.readline().strip()
    router.api_key()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    names = [f"W{i:02}" for i in range(1, len(models)+1)]
    random.SystemRandom().shuffle(names)
    with ThreadPoolExecutor(10) as pool:
        futures = [pool.submit(trial, root / name, model, contract, craft=True)
                   for name, model in zip(names, models)]
        for f in futures:
            f.result()


def report(root, ideas=IDEAS):
    blind = root / "blind"
    blind.mkdir(exist_ok=True)
    table = []
    charges = unknown = Decimal(0)
    for folder in sorted(root.glob("W*")):
        rows = {}
        for file in sorted(folder.glob("*.json")):
            row = json.loads(file.read_text())
            story, i, _ = file.stem.split("-")
            rows.setdefault((story, int(i)), []).append(row)
        if not rows:
            continue
        pages = []
        for (story, i), values in rows.items():
            last = values[-1]
            cost = sum(Decimal(r.get("usd", "0")) for r in values)
            unknown += sum(Decimal(r["reserved"]) for r in values if "usd" not in r)
            charges += cost
            table.append(dict(model=last["model"], story=story, page=i, ok=int("page" in last),
                              seconds=round(sum(r["seconds"] for r in values), 5), usd=str(cost),
                              attempts=len(values), speech_chars=len(last.get("speech", "")), duration=""))
            if "page" in last:
                pages.append(dict(story=story, turn=i, idea=ideas.get((story, i)), **last["page"]))
        router.write(blind / (folder.name + ".json"), pages)
        print(folder.name, table[-1]["model"], len(pages), "pages")
    with (root / "pages.csv").open("w") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    print("Reported USD", charges, "unresolved maximum", unknown)


def smoke(contract):
    for hero, history in (("Maple", []), ("Maple", [OPENING]), ("Pip", [PIP_OPENING])):
        spec = dict(history=history, hero=hero, openings=[], retry=False)
        if history:
            spec["idea"] = "more bears"
        template = contract(spec)["request"]
        assert template["model"] == router.ROUTE
        for model in MODELS:
            request(template, model, craft=True)
        assert "page" not in contract(spec, output="{}")
        assert "page" not in contract(spec, output=json.dumps(OPENING if history else PIP_OPENING))
    accepted = contract(dict(history=[], hero="Pip", openings=[], retry=False), output=json.dumps(PIP_OPENING))
    assert accepted["speech"] == "Rattle, rattle! What a funny sound. Can you make a song, Pip?"
    print("PASS HOST reader contract, writer payloads, opening, voice, repeats and invalid outputs", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--classpath")
    variant = arg.add_mutually_exclusive_group()
    variant.add_argument("--craft", action="store_true", help="Editorial invitation and linked-account metering")
    variant.add_argument("--play", action="store_true", help="Additional note about consequences and questions")
    action = arg.add_mutually_exclusive_group()
    action.add_argument("--live", action="store_true")
    action.add_argument("--check", action="store_true")
    options = arg.parse_args()
    root = PLAY if options.play else CRAFT if options.craft else ROOT
    if options.live or options.check:
        bridge = Contract(options.classpath)
        try:
            smoke(bridge)
            if options.live:
                live(root, bridge)
        finally:
            bridge.close()
    if not options.check:
        report(root)
