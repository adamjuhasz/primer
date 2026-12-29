"""Offline HOST comparison of the voice increment only. Never certifies a build."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import compare
else:
    import compare

WATCHDOG = "264d1c2a06c03aa6847c8c95df1fa730f13f9d2ec2a9bd8c57947a0e858bff9c"
PWM = compare.PREFIX + "policy/PhoneWindowManager"
SIDE = PWM + "$PrimerSide;"
HOOKS = (
    "interceptKeyBeforeQueueing(Landroid/view/KeyEvent;I)I",
    "onDefaultDisplayFocusChangedLw(Lcom/android/server/policy/WindowManagerPolicy$WindowState;)V",
    "startedGoingToSleepGlobal(I)V",
)
POWER = PWM + ";->trackPrimerPowerHold(Landroid/view/KeyEvent;Z)V"


def audit(before, after, resources, framework):
    delta = compare.changes(before, after)
    # Same owner boundary as the original button patch. Never mask synthetic drift.
    outside, missing = compare.scope("button", delta)
    if SIDE in before or SIDE not in after or not any(k.startswith(SIDE + "->") for k in after):
        missing.append("new PrimerSide class with methods")
    for signature in HOOKS:
        key = PWM + ";->" + signature
        if key not in before or key not in after or key not in delta:
            missing.append(key)
    blocked = []
    if POWER not in before or POWER in delta:
        blocked.append("power hold method changed or missing")
    if outside or missing:
        blocked.append("unexpected changes or missing voice targets")
    if resources:
        blocked.append("JAR resources changed")
    if framework:
        blocked.append("framework resource IDs, names or visibility changed")
    return {"kind": "HOST_INCREMENT_ONLY", "status": "BLOCKED" if blocked else "REVIEW",
            "blocked": blocked, "outside": outside, "missing": missing, "changes": delta,
            "resources": resources, "framework_changes": framework}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("voice", type=Path)
    parser.add_argument("--watchdog", type=Path,
                        default=Path(".local/increments/host-run/watchdog/services.jar"))
    parser.add_argument("--stock", type=Path, default=Path(".local/increments/reference-framework-res.apk"))
    parser.add_argument("--framework", required=True, type=Path, help="actual voice build framework-res.apk")
    args = parser.parse_args()
    paths = vars(args)
    hashes = {k: compare.digest(p) for k, p in paths.items()}
    compare.require(hashes["watchdog"] == WATCHDOG, "wrong stage 3 predecessor")
    compare.require(hashes["stock"] == compare.STOCK_FRAMEWORK, "wrong archived framework")
    old, old_resources = compare.entries(args.watchdog)
    new, new_resources = compare.entries(args.voice)
    report = audit(compare.inventory(args.watchdog, old), compare.inventory(args.voice, new),
                   compare.changes(old_resources, new_resources),
                   compare.changes(compare.framework(args.stock), compare.framework(args.framework)))
    compare.require(hashes == {k: compare.digest(p) for k, p in paths.items()}, "input changed during analysis")
    report.update(sha256=hashes, dex={"watchdog": old, "voice": new})
    print(json.dumps(report, indent=2))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
