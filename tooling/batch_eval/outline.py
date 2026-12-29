"""Independent text-only five-page check. One unique input and one reservation."""
import argparse
from datetime import datetime, timezone
import json
import time

from tooling.story_eval import router
from tooling.batch_eval.story import ROOT, plan, validate

SEED = dict(illustration="Maple finds a tiny golden bell under a blue mushroom",
            lines=[dict(text="What a tiny bell!", cue="surprised"),
                   dict(text="Who could it belong to?", cue="curious")],
            memory=dict(story_so_far="Maple found a bell under a mushroom.",
                        remember="The bell is small and golden.", in_play="Finding its owner"))


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def run():
    router.api_key()
    folder = ROOT / "outline-five"
    folder.mkdir(mode=0o700)
    ledger = router.Ledger(folder, "0.04")
    status = dict(start=timestamp())
    started = time.monotonic()
    try:
        reply = ledger.call("five", plan([SEED], 5))
        data = json.loads(reply["output"])["pages"]
        if len(data) != 5:
            raise ValueError("Bad outline")
        past = [SEED]
        for page in data:
            past.append(validate(page, past))
        status.update(pages=5, cost=reply["cost"])
    except Exception as exc:
        status["error"] = type(exc).__name__
        raise
    finally:
        status.update(end=timestamp(), seconds=round(time.monotonic() - started, 3))
        router.write(folder / "result.json", status)
        print(status, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    try:
        run()
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
