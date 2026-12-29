"""An unresolved picnic over 24 page turns. Observe what changes and what comes back."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import re
import sys

from tooling.story_eval import writers as w

ROOT = Path("bench/results/writers-picnic-01")
MODELS = (
    "meta/muse-glimmer-1.5", "openai/gpt-6.1-terra", w.router.ROUTE,
    "google/gemini-3.5-flash-lite", "meta/muse-ember-1.1", "openai/gpt-6-luna",
    "minimax/minimax-m4", "z-ai/glm-5.3-flashx", "anthropic/claude-haiku-5.5",
    "moonshotai/kimi-k3.2-flash",
)
START = dict(illustration="Moss holds a picnic basket of pears while Dot the mouse in a green hat with a feather peeks out",
             lines=[dict(cue="playfully", text="One pear, two pears, three pears..."),
                    dict(cue="surprised", text="Dot! You're not a pear!")],
             memory=dict(story_so_far="Moss found his friend Dot hiding in his basket of pears.",
                         remember="Dot is a little mouse wearing a green hat with a feather.",
                         in_play="A picnic for two."))
CASES = {"picnic": (24, "Moss", START)}
IDEAS = {("picnic", 5): "a rocket", ("picnic", 12): "underwater", ("picnic", 19): "the mouse"}


def live(contract):
    if (len(MODELS) != len(set(MODELS)) or not set(MODELS) <= set(w.MODELS)
            or len(MODELS) * 2 * CASES["picnic"][0] * w.MAX_COST > w.Decimal("19.20")):
        raise ValueError("Unexpected routes or budget")
    if "request" not in contract(dict(history=[START], hero="Moss", retry=False, openings=[])):
        raise ValueError("Opening rejected")
    os.environ["OPENROUTER_API_KEY"] = sys.stdin.readline().strip()
    w.router.api_key()
    ROOT.mkdir(mode=0o700)
    labels = [f"W{i:02}" for i in range(1, 1+len(MODELS))]
    random.SystemRandom().shuffle(labels)
    with ThreadPoolExecutor(8) as pool:
        futures = [pool.submit(w.trial, ROOT / label, model, contract, cases=CASES, craft=True, ideas=IDEAS)
                   for label, model in zip(labels, MODELS)]
        for future in futures:
            future.result()


def summarize(history):
    if len(history) < 19:
        return ("partial", "", "", "")
    at = history[18]
    def words(text):
        return set(re.findall(r"\b\w+\b", text.casefold()))

    recent = words(" ".join(p["illustration"] + " " + " ".join(line["text"] for line in p["lines"])
                            for p in history[13:18]))
    notes = words(" ".join(history[17]["memory"].values()))
    visual = words(at["illustration"])
    spoken = words(" ".join(line["text"] for line in at["lines"]))
    names = {"dot", "mouse"}
    source = "recent" if recent & names else "memory" if notes & names else "neither"
    return source, "dot" in spoken | visual, {"green", "hat"} <= visual, bool(visual & {"feather", "feathered"})


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--classpath")
    args = cli.parse_args()
    if args.live:
        bridge = w.Contract(args.classpath)
        try:
            live(bridge)
        finally:
            bridge.close()
    w.report(ROOT, IDEAS)
    for path in sorted((ROOT / "blind").glob("*.json")):
        print(path.stem, *summarize(json.loads(path.read_text())))
