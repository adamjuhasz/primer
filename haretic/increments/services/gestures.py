"""Stage 7 services comparison on a verified stage 5 restore. No image assembly."""
import argparse
import json
from pathlib import Path
import tempfile

if __package__:
    from . import hold, raw, services as s, voice
else:
    import hold
    import raw
    import services as s
    import voice


PATCH = s.HERE.parent / "voice/gestures.patch"
PATCH_HASH = "9acdaf69f09b9e1a81980c302a896e454fc0d9c7902ab470df0d4e17cb1f1333"
HOLD = ("58074084edbc7e0cd955954fac58c0c1fd28c75e047e7856a207dd90c47f1d5b",
        "111c9dd46718001f929bb8d73d209e019e4360e2070bcb02eab6ccd718803ab9")


def check_patches(root, state):
    for patch, digest in ((hold.PATCH, hold.PATCH_HASH), (PATCH, PATCH_HASH)):
        s.require(patch.resolve() == patch and s.sha(patch.read_bytes()) == digest,
                  f"Unexpected {patch.name}")
    # Check both deltas before compiling or changing the restored checkout.
    with tempfile.TemporaryDirectory() as temp:
        scratch = Path(temp)
        policy = scratch / s.POLICY
        policy.parent.mkdir(parents=True)
        policy.write_bytes((root / s.POLICY).read_bytes())
        if state == "raw":
            s.git(scratch, "apply", "--whitespace=error", hold.PATCH)
        elif state == "gestures":
            s.git(scratch, "apply", "-R", "--whitespace=error", PATCH)
        s.require(s.sha(policy.read_bytes()) == s.HOLD_POLICY, "Unexpected hold policy")
        s.git(scratch, "apply", "--whitespace=error", PATCH)
        s.require(s.sha(policy.read_bytes()) == s.GESTURES_POLICY, "Unexpected gestures policy")


def check_hold(android, result, state):
    previous = raw.verify_history(android, result, hold.RAW_REPORT, state)
    s.require(tuple(previous["files"][k] for k in s.OUTPUTS[:2]) == hold.RAW, "Unrecognized stage 5 pair")
    current = s.inspect_outputs(result / "hold", "hold", s.HOLD_POLICY)
    s.require(tuple(current["files"][k] for k in s.OUTPUTS[:2]) == HOLD,
              "Unrecognized stage 6 JAR or profile")
    expected = voice.comparison(("raw", previous), ("hold", current), {hold.PATCH.name: hold.PATCH_HASH})
    report = result / "hold.json"
    s.require(report.is_file() and not report.is_symlink() and
              json.loads(report.read_text()) == expected, "Invalid hold report")
    if state == "hold":
        live = android / "out/target/product/r1/system/framework"
        s.require(s.inspect_outputs(live, "hold", s.HOLD_POLICY) == current, "Live hold outputs differ")
    return current


def preflight(android, result, state):
    root = android / "frameworks/base"
    if state == "raw":
        hold.preflight(android, result)
        current = None
    else:
        current = check_hold(android, result, state)
    folder = result / "gestures"
    report = result / "gestures.json"
    s.require(not report.exists() and not report.is_symlink(), f"Existing {report}")
    if state == "gestures":
        s.require(folder.is_dir() and not folder.is_symlink(), "Missing partial gestures build")
    else:
        s.require(not folder.exists() and not folder.is_symlink(), f"Existing {folder}")
    check_patches(root, state)
    return current


def run(android, result, build, state="raw"):
    current = preflight(android, result, state)
    print("Stage 7 gestures preflight passed", flush=True)
    if not build:
        return
    if state == "raw":
        hold.run(android, result, True)
        current = check_hold(android, result, "hold")
    root = android / "frameworks/base"
    if state == "gestures":
        archive = Path(tempfile.mkdtemp(prefix="failed-gestures-", dir=result))
        (result / "gestures").rename(archive / "gestures")
        print(f"Saved previous attempt in {archive}", flush=True)
    else:
        s.require(s.sha(PATCH.read_bytes()) == PATCH_HASH, "Gestures patch changed during build")
        s.git(root, "apply", "--whitespace=error", PATCH)
    updated = s.build(android, result, "gestures")
    report = voice.comparison(("hold", current), ("gestures", updated), {PATCH.name: PATCH_HASH})
    with (result / "gestures.json").open("x") as output:
        json.dump(report, output, sort_keys=True, indent=2)
        output.write("\n")
    print(json.dumps(report, sort_keys=True, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="modify disposable restore and compile")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--from-hold", action="store_const", dest="state", const="hold",
                        help="reuse a completed stage 6 build")
    source.add_argument("--retry", action="store_const", dest="state", const="gestures",
                        help="archive an incomplete stage 7 attempt and recompile its exact source")
    parser.set_defaults(state="raw")
    args = parser.parse_args()
    android = Path("/work/android")
    s.check_builder(android)
    run(android, Path("/work/services-results"), args.build, args.state)


if __name__ == "__main__":
    main()
