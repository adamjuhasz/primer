"""Optional fifth HOST services comparison after voice.py. No image assembly."""
import argparse
import json
import os
from pathlib import Path

if __package__:
    from . import services as s, voice, watchdog
else:
    import services as s
    import voice
    import watchdog


PATCH = s.HERE.parent / "voice/side-key.patch"
PATCH_HASH = "f8f8b68c4f4d177659271801a18bd8690045a926d904101dad0560785b91d4e9"
VOICE = ("192f315d5d3a2de8a8f42fff9726f53229bdb8ed5905b41b5a291c0d707fb3dd",
         "3d1b0fe41374276ef2faebed1dedb3f503282314836ba878ccdb7ff91cf36d1e")
BUTTON_POLICY = "b091071f3e9fe9a83b14eaed134be0cdc632dde90bfa81b59e8f598c122a91ea"


def check_history(android, result, state):
    root = android / "frameworks/base"
    s.check_dependency(android / "packages/apps/FaceUnlock")
    s.verify(root, state)
    s.require(s.feature_input(android) == s.UPSTREAM_FEATURES, "Refusing stripped hardware features")
    s.require(result.resolve() == result and result.is_dir(), "Missing services results")

    stages = {}
    policies = {"baseline": s.sha(s.git(root, "show", "HEAD:" + s.POLICY)),
                "button": BUTTON_POLICY, "watchdog": BUTTON_POLICY, "voice": s.VOICE_POLICY}
    for name, accepted in {**voice.ACCEPTED, "voice": VOICE}.items():
        outputs = s.inspect_outputs(result / name, name, policies[name])
        s.require(tuple(outputs["files"][k] for k in s.OUTPUTS[:2]) == accepted,
                  f"Unrecognized {name} JAR or profile")
        stages[name] = (name, outputs)
    reports = {
        "comparison.json": voice.comparison(stages["baseline"], stages["button"]),
        "watchdog.json": voice.comparison(stages["button"], stages["watchdog"],
                                          {"heartbeat.patch": watchdog.HEARTBEAT_HASH, **s.WATCHDOG_HASHES}),
        "voice.json": voice.comparison(stages["watchdog"], stages["voice"],
                                       {voice.PATCH.name: voice.PATCH_HASH}),
    }
    for name, expected in reports.items():
        path = result / name
        s.require(path.is_file() and not path.is_symlink() and json.loads(path.read_text()) == expected,
                  f"Invalid {name}")
    for patch, digest in ((voice.PATCH, voice.PATCH_HASH), (PATCH, PATCH_HASH)):
        s.require(patch.resolve() == patch and s.sha(patch.read_bytes()) == digest, f"Unexpected {patch.name}")
    return stages["voice"][1]


def verify_history(android, result, report_sha256, state):
    """Check the stage 5 reports and saved files even after a later build."""
    previous = check_history(android, result, state)
    path = result / "raw.json"
    s.require(path.is_file() and not path.is_symlink(), "Missing raw report")
    report = path.read_bytes()
    s.require(s.sha(report) == report_sha256, "Unexpected raw report digest")
    current = s.inspect_outputs(result / "raw", "raw", s.RAW_POLICY)
    expected = voice.comparison(("voice", previous), ("raw", current), {PATCH.name: PATCH_HASH})
    s.require(json.loads(report) == expected, "Invalid raw report")
    log = android / "out/.ninja_log"
    s.require(log.resolve() == log and log.is_file() and log.stat().st_size, "Missing Ninja history")
    return current


def verify_warm(android, result, report_sha256):
    """Verify a completed restore without modifying the checkout or running Soong."""
    current = verify_history(android, result, report_sha256, "raw")
    live = android / "out/target/product/r1/system/framework"
    s.require(s.inspect_outputs(live, "raw", s.RAW_POLICY) == current, "Live raw outputs differ")


def preflight(android, result):
    previous = check_history(android, result, "voice")
    for name in ("raw", "raw.json"):
        path = result / name
        s.require(not path.exists() and not path.is_symlink(), f"Existing {path}")
    live = android / "out/target/product/r1/system/framework"
    s.require(s.inspect_outputs(live, "voice", s.VOICE_POLICY) == previous, "Live voice outputs differ")
    s.git(android / "frameworks/base", "apply", "--check", "--whitespace=error", PATCH)
    return previous


def run(android, result, build):
    previous = preflight(android, result)
    print("Raw button preflight passed", flush=True)
    if not build:
        return
    root = android / "frameworks/base"
    s.git(root, "apply", "--whitespace=error", PATCH)
    current = s.build(android, result, "raw")
    report = voice.comparison(("voice", previous), ("raw", current), {PATCH.name: PATCH_HASH})
    with (result / "raw.json").open("x") as output:
        json.dump(report, output, sort_keys=True, indent=2)
        output.write("\n")
    print(json.dumps(report, sort_keys=True, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--build", action="store_true", help="modify disposable restore and compile")
    modes.add_argument("--verify-warm", metavar="RAW_REPORT_SHA256",
                       help="only verify an already built stage 5 workspace against a trusted report")
    args = parser.parse_args()
    android = Path("/work/android")
    s.check_builder(android)
    result = Path("/work/services-results")
    if args.verify_warm is not None:
        os.environ["GIT_OPTIONAL_LOCKS"] = "0"
        verify_warm(android, result, args.verify_warm)
        print("Warm stage 5 services verification passed")
        return
    run(android, result, args.build)


if __name__ == "__main__":
    main()
