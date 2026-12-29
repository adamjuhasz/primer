"""Opt-in HOST comparison after watchdog.py. No image assembly or installation."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import services as s, watchdog
else:
    import services as s
    import watchdog


PATCH = s.HERE.parent / "voice/side-voice.patch"
PATCH_HASH = "f717ce8b7a7984cdee104a328c45292aba7d530d80dd90f487bc498032d8821b"
# The compared JAR and profile are reproducible. Check build-specific ART outputs
# against that run's reports and the live checkout instead of substituting them.
ACCEPTED = {
    "baseline": ("61196c18bab505acc9c6110e880c4824796c09286c5e28e0322dfa373e8c9434",
                 "debd06f21f489d0d6dc71906d9f4db561f5a9267fc9e0aad72cfd3cc6682d29e"),
    "button": ("8368d27025692fe756af3a42830d730905724b195bee45d65d56f86b10370b3f",
               "ece0ed520a57f276c4f349d5eb3f24e640948a7b802672abc4cfd851992a6b63"),
    "watchdog": ("264d1c2a06c03aa6847c8c95df1fa730f13f9d2ec2a9bd8c57947a0e858bff9c",
                 "d32d95f78f9a9b0a82032900cd1b00073ed025b2105b08e0ae8c41b7d041433a"),
}


def comparison(before, after, inputs=None):
    first, second = before[1], after[1]
    s.require(first["dex"] != second["dex"], "Unchanged services DEX")
    report = {"revision": s.REV, before[0]: first, after[0]: second,
              "changed": [k for k in s.OUTPUTS if first["files"][k] != second["files"][k]]}
    if inputs:
        report["inputs"] = inputs
    return report


def preflight(android, result):
    root = android / "frameworks/base"
    s.check_dependency(android / "packages/apps/FaceUnlock")
    s.verify(root, "watchdog")
    s.require(s.feature_input(android) == s.UPSTREAM_FEATURES, "Refusing stripped hardware features")
    s.require(result.resolve() == result and result.is_dir(), "Missing services results")
    for name in ("voice", "voice.json"):
        path = result / name
        s.require(not path.exists() and not path.is_symlink(), f"Existing {path}")

    policy = s.sha((root / s.POLICY).read_bytes())
    stages = {}
    for name, accepted in ACCEPTED.items():
        digest = s.sha(s.git(root, "show", "HEAD:" + s.POLICY)) if name == "baseline" else policy
        outputs = s.inspect_outputs(result / name, name, digest)
        s.require(tuple(outputs["files"][k] for k in s.OUTPUTS[:2]) == accepted,
                  f"Unrecognized {name} JAR or profile")
        stages[name] = (name, outputs)
    inputs = {"heartbeat.patch": watchdog.HEARTBEAT_HASH, **s.WATCHDOG_HASHES}
    reports = {
        "comparison.json": comparison(stages["baseline"], stages["button"]),
        "watchdog.json": comparison(stages["button"], stages["watchdog"], inputs),
    }
    for name, expected in reports.items():
        path = result / name
        s.require(path.is_file() and not path.is_symlink() and json.loads(path.read_text()) == expected,
                  f"Invalid {name}")
    live = android / "out/target/product/r1/system/framework"
    previous = stages["watchdog"][1]
    s.require(s.inspect_outputs(live, "watchdog", policy) == previous, "Live watchdog outputs differ")
    s.require(PATCH.resolve() == PATCH and s.sha(PATCH.read_bytes()) == PATCH_HASH, "Unexpected voice patch")
    s.git(root, "apply", "--check", "--whitespace=error", PATCH)
    return previous


def run(android, result, build):
    previous = preflight(android, result)
    print("Voice preflight passed", flush=True)
    if not build:
        return
    root = android / "frameworks/base"
    s.git(root, "apply", "--whitespace=error", PATCH)
    current = s.build(android, result, "voice")
    report = comparison(("watchdog", previous), ("voice", current), {PATCH.name: PATCH_HASH})
    with (result / "voice.json").open("x") as output:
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
