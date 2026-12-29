"""Optional fifth HOST services comparison after voice.py. No image assembly."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import services as s, voice, watchdog
else:
    import services as s
    import voice
    import watchdog


PATCH = s.HERE.parent / "voice/side-key.patch"
PATCH_HASH = "a81d313c2776b4af9845ccb6645791efde46ae0059d0efca8afdc254f3b460f2"
VOICE = ("192f315d5d3a2de8a8f42fff9726f53229bdb8ed5905b41b5a291c0d707fb3dd",
         "3d1b0fe41374276ef2faebed1dedb3f503282314836ba878ccdb7ff91cf36d1e")
BUTTON_POLICY = "b091071f3e9fe9a83b14eaed134be0cdc632dde90bfa81b59e8f598c122a91ea"


def preflight(android, result):
    root = android / "frameworks/base"
    s.check_dependency(android / "packages/apps/FaceUnlock")
    s.verify(root, "voice")
    s.require(s.feature_input(android) == s.UPSTREAM_FEATURES, "Refusing stripped hardware features")
    s.require(result.resolve() == result and result.is_dir(), "Missing services results")
    for name in ("raw", "raw.json"):
        path = result / name
        s.require(not path.exists() and not path.is_symlink(), f"Existing {path}")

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
    live = android / "out/target/product/r1/system/framework"
    previous = stages["voice"][1]
    s.require(s.inspect_outputs(live, "voice", s.VOICE_POLICY) == previous, "Live voice outputs differ")
    for patch, digest in ((voice.PATCH, voice.PATCH_HASH), (PATCH, PATCH_HASH)):
        s.require(patch.resolve() == patch and s.sha(patch.read_bytes()) == digest, f"Unexpected {patch.name}")
    s.git(root, "apply", "--check", "--whitespace=error", PATCH)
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
    parser.add_argument("--build", action="store_true", help="modify disposable restore and compile")
    args = parser.parse_args()
    android = Path("/work/android")
    s.check_builder(android)
    run(android, Path("/work/services-results"), args.build)


if __name__ == "__main__":
    main()
