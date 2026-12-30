"""Opt-in stage 6 services comparison on a verified stage 5 restore. No image assembly."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import raw, services as s, voice
else:
    import raw
    import services as s
    import voice


PATCH = s.HERE.parent / "voice/hold-to-talk.patch"
PATCH_HASH = "1edb06ff2acb592c8d245ce3ba85bd836c8e032965d15e397e20e09ac1102add"
RAW_REPORT = "fabd5112c9c22e19e1def34bd5a833da05e4d7a6ed0eed056f1506ebce92880c"
RAW = ("4b85df911cfb878b5c74ecd0667ab4618628c476b9b8167b987afa5ed39c6158",
       "53ec155834c64a0e4ea8dffb0d7031ce5d71e2a0393691da6c329cf273fc7cf2")


def preflight(android, result):
    raw.verify_warm(android, result, RAW_REPORT)
    previous = s.inspect_outputs(result / "raw", "raw", s.RAW_POLICY)
    s.require(tuple(previous["files"][k] for k in s.OUTPUTS[:2]) == RAW, "Unrecognized stage 5 JAR or profile")
    for name in ("hold", "hold.json"):
        path = result / name
        s.require(not path.exists() and not path.is_symlink(), f"Existing {path}")
    s.require(PATCH.resolve() == PATCH and s.sha(PATCH.read_bytes()) == PATCH_HASH, "Unexpected hold patch")
    s.git(android / "frameworks/base", "apply", "--check", "--whitespace=error", PATCH)
    return previous


def run(android, result, build):
    previous = preflight(android, result)
    print("Stage 6 hold preflight passed", flush=True)
    if not build:
        return
    s.git(android / "frameworks/base", "apply", "--whitespace=error", PATCH)
    current = s.build(android, result, "hold")
    report = voice.comparison(("raw", previous), ("hold", current), {PATCH.name: PATCH_HASH})
    with (result / "hold.json").open("x") as output:
        json.dump(report, output, sort_keys=True, indent=2)
        output.write("\n")
    print(json.dumps(report, sort_keys=True, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="modify disposable restore and compile")
    args = parser.parse_args()
    android = Path("/work/android")
    s.check_builder(android)
    run(android, Path("/work/services-results"), args.build)


if __name__ == "__main__":
    main()
