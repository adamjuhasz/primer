"""Offline HOST comparison of stage 5 against the pinned stage 4 voice services."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import compare, voice
else:
    import compare
    import voice


VOICE = "192f315d5d3a2de8a8f42fff9726f53229bdb8ed5905b41b5a291c0d707fb3dd"
PRESS = voice.PWM + "$PrimerPress;"
OLD = (voice.SIDE, voice.POWER, voice.PWM + ";->notifyPrimerSide(Landroid/view/KeyEvent;Z)V")
NEW = (PRESS, voice.PWM + ";->interceptPrimerSide(Landroid/view/KeyEvent;ZZ)Z",
       PRESS + "->heartbeat()V", PRESS + "->shutdown()V", PRESS + "->stillDown()Z",
       PRESS + "->begin()V", PRESS + "->end(ZJ)V", PRESS + "->cancel()V")
HOOKS = tuple(voice.PWM + ";->" + method for method in voice.HOOKS)


def audit(before, after, resources, framework):
    delta = compare.changes(before, after)
    outside, missing = compare.scope("button", delta)
    missing.extend("remove " + key for key in OLD if key not in before or key in after)
    missing.extend("add " + key for key in NEW if key in before or key not in after)
    for key in HOOKS:
        if key not in before or key not in after or (key == HOOKS[0]) != (key in delta):
            missing.append(("change " if key == HOOKS[0] else "preserve ") + key)
    blocked = []
    if outside or missing:
        blocked.append("unexpected changes or missing raw button targets")
    if resources:
        blocked.append("JAR resources changed")
    if framework:
        blocked.append("framework resource IDs, names or visibility changed")
    return {"kind": "HOST_INCREMENT_ONLY", "status": "BLOCKED" if blocked else "REVIEW",
            "blocked": blocked, "outside": outside, "missing": missing, "changes": delta,
            "resources": resources, "framework_changes": framework}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("--voice", type=Path, default=Path(".local/increments/host-run/voice/services.jar"))
    parser.add_argument("--stock", type=Path, default=Path(".local/increments/reference-framework-res.apk"))
    parser.add_argument("--framework", required=True, type=Path, help="actual stage 5 build framework-res.apk")
    args = parser.parse_args()
    paths = vars(args)
    hashes = {k: compare.digest(p) for k, p in paths.items()}
    compare.require(hashes["voice"] == VOICE, "wrong stage 4 predecessor")
    compare.require(hashes["stock"] == compare.STOCK_FRAMEWORK, "wrong archived framework")
    old, old_resources = compare.entries(args.voice)
    new, new_resources = compare.entries(args.raw)
    report = audit(compare.inventory(args.voice, old), compare.inventory(args.raw, new),
                   compare.changes(old_resources, new_resources),
                   compare.changes(compare.framework(args.stock), compare.framework(args.framework)))
    compare.require(hashes == {k: compare.digest(p) for k, p in paths.items()}, "input changed during analysis")
    report.update(sha256=hashes, dex={"voice": old, "raw": new})
    print(json.dumps(report, indent=2))
    return 1  # A scoped change still requires review.


if __name__ == "__main__":
    raise SystemExit(main())
