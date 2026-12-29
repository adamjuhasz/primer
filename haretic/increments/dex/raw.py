"""Offline HOST comparison of stage 5 against the pinned stage 4 voice services."""
import argparse
import json
import re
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
       PRESS + "->begin()V", PRESS + "->end(ZJ)V", PRESS + "->confirmClick()V",
       PRESS + "->cancel()V")
HOOKS = tuple(voice.PWM + ";->" + method for method in voice.HOOKS)


def focus_chain(policy, callback):
    """Follow the generated Runnable through the R8 bridge to its Java lambda."""
    window = "Lcom/android/server/policy/WindowManagerPolicy$WindowState;"
    owner = voice.PWM + ";"

    def trace(caller, name_pattern, signature):
        # Require exactly one reference and its complete, unique definition.
        # Canonicalize only the generated names. Keep every instruction, flag,
        # register, argument type, call target and return type for comparison.
        prefix = owner + "->"
        names = re.findall(re.escape(prefix) + "(" + name_pattern + ")" + re.escape(signature),
                           caller)
        compare.require(len(names) == 1, "ambiguous or missing focus call")
        method = names[0] + signature
        bodies = re.findall(r"^\.method [^\n]* " + re.escape(method) +
                            r"\n.*?^\.end method$", policy, re.M | re.S)
        compare.require(len(bodies) == 1, "ambiguous or missing focus method")
        return bodies[0], names[0]

    bridge, bridge_id = trace(callback, r"\$r8\$lambda\$[a-zA-Z0-9_-]+",
                              "(" + owner + window + ")V")
    target, target_id = trace(bridge, r"lambda\$onDefaultDisplayFocusChangedLw\$[0-9]+",
                              "(" + window + ")V")
    return "\n".join((callback.replace(owner + "->" + bridge_id + "(", owner + "-><focus-bridge>("),
                      bridge.replace(bridge_id, "<focus-bridge>", 1)
                            .replace(owner + "->" + target_id + "(", owner + "-><focus-body>("),
                      target.replace(target_id, "<focus-body>", 1)))


def focus_sources(path, dex):
    """Read the focus hook and every generated method through the wheel callback."""
    def inspect(name):
        return "\n".join(compare.run(
            "java", "-Xmx768m", "-Dinspect=" + name, "-cp",
            compare.SDK / "cmdline-tools/latest/lib/apkanalyzer-classpath.jar",
            Path(__file__).with_name("Inventory.java"), path, *sorted(dex)))

    text = inspect(voice.PWM + ";")
    method = re.findall(r"^\.method [^\n]* " + re.escape(voice.HOOKS[1]) +
                        r"\n.*?^\.end method$", text, re.M | re.S)
    compare.require(len(method) == 1, "expected one focus hook")
    targets = re.findall(re.escape(voice.PWM) + r"\$\$ExternalSyntheticLambda[0-9]+;", method[0])
    compare.require(len(targets) == 2 and targets[0] == targets[1], "unexpected focus targets")
    return method[0], targets[0], focus_chain(text, inspect(targets[0]))


def focus_rename(old, new):
    """Compare the entire hook and generated class, including its invocation target."""
    hook, name, body = old
    other_hook, other_name, other_body = new
    if (name != other_name and body and name in body and name in hook
            and hook.replace(name, other_name) == other_hook
            and body.replace(name, other_name) == other_body):
        return [name, other_name]
    return None


def audit(before, after, resources, framework, focus=None):
    delta = compare.changes(before, after)
    outside, missing = compare.scope("button", delta)
    missing.extend("remove " + key for key in OLD if key not in before or key in after)
    missing.extend("add " + key for key in NEW if key in before or key not in after)
    renamed = focus_rename(*focus) if focus else None
    for key in HOOKS:
        if key == HOOKS[1] and renamed and key in before and key in after:
            continue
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
            "resources": resources, "framework_changes": framework, "focus_rename": renamed}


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
    before, after = compare.inventory(args.voice, old), compare.inventory(args.raw, new)
    focus = None
    if before.get(HOOKS[1]) != after.get(HOOKS[1]):
        focus = focus_sources(args.voice, old), focus_sources(args.raw, new)
    report = audit(before, after,
                   compare.changes(old_resources, new_resources),
                   compare.changes(compare.framework(args.stock), compare.framework(args.framework)), focus)
    compare.require(hashes == {k: compare.digest(p) for k, p in paths.items()}, "input changed during analysis")
    report.update(sha256=hashes, dex={"voice": old, "raw": new})
    print(json.dumps(report, indent=2))
    return 1  # A scoped change still requires review.


if __name__ == "__main__":
    raise SystemExit(main())
