"""Offline HOST comparison of stage 6 hold-to-talk against the verified 1750 relay."""
import argparse
import json
from pathlib import Path
import re

if __package__:
    from . import compare, raw
else:
    import compare
    import raw


PREDECESSOR = "4b85df911cfb878b5c74ecd0667ab4618628c476b9b8167b987afa5ed39c6158"
HOLD_JAR = "58074084edbc7e0cd955954fac58c0c1fd28c75e047e7856a207dd90c47f1d5b"
MIDI = "Lcom/android/server/midi/MidiService$Device;"
SERVER = "setDeviceServer(Landroid/media/midi/IMidiDeviceServer;)V"
MIDI_RECORD = MIDI + "->" + SERVER
PRESS = raw.PRESS
POLICY = raw.voice.PWM + ";"
OBSERVER = raw.voice.PWM + "$SettingsObserver;"
CTOR = (PRESS + "-><init>(" + POLICY + "Landroid/view/InputDevice;JLjava/lang/Object;"
        "Lcom/android/server/policy/WindowManagerPolicy$WindowState;ZZJ")
OLD = (PRESS + "->begin()V", CTOR + ")V")
NEW = (PRESS + "->begin(" + PRESS + ")V", CTOR + "Z)V",
       PRESS + "->claimForSystem()V", PRESS + "->cancelDelivery()V")
SEND = "send(Ljava/lang/String;J)V"
ROUTE = "interceptPrimerSide(Landroid/view/KeyEvent;ZZ)Z"
DUMP = "dump(Ljava/lang/String;Ljava/io/PrintWriter;[Ljava/lang/String;)V"
CHANGED = (PRESS, POLICY, POLICY + "->" + DUMP, POLICY + "->" + ROUTE, POLICY + "->updateSettings()V",
           OBSERVER + "->observe()V", PRESS + "->heartbeat()V",
           PRESS + "->" + SEND, PRESS + "->shutdown()V", PRESS + "->cancel()V")
PRESERVED = raw.HOOKS + tuple(PRESS + "->" + method for method in (
    "stillDown()Z", "end(ZJ)V", "confirmClick()V", "eligible()Z",
    "physicalState(I)Z", "sameDevice(Landroid/view/InputDevice;)Z"))


def method(text, signature):
    methods = re.findall(r"^\.method [^\n]* " + re.escape(signature) +
                         r"\n(.*?)^\.end method$", text, re.M | re.S)
    compare.require(len(methods) == 1, "missing or ambiguous method: " + signature)
    return methods[0]


def relay_action(text):
    """Inspect the actual send method, not a marker elsewhere in services."""
    send = method(text, SEND)
    strings = re.findall(r'const-string(?:/jumbo)? \w+, "([^"]+)"', send)
    actions = [value for value in strings if value.startswith("org.primer.book.SIDE_")]
    compare.require(len(actions) == 1, "missing or ambiguous relay action")
    if actions[0] == "org.primer.book.SIDE_KEY_V3":
        compare.require({"layout", "hold_to_talk", "click_hold_to_talk"}.issubset(strings)
                        and "->clickHoldToTalk:Z" in send
                        and send.count("->putExtra(Ljava/lang/String;Ljava/lang/String;)") == 2,
                        "missing layout extra or snapshot")
    return actions[0]


def check_layout(policy, observer):
    update = method(policy, "updateSettings()V")
    observe = method(observer, "observe()V")
    route = method(policy, ROUTE)
    dump = method(policy, DUMP)
    compare.require(dump.count('"mPrimerSideButtonLayout="') == 1 and
                    "->mPrimerClickHoldToTalk:Z" in dump and '"click_hold_to_talk"' in dump and
                    '"hold_to_talk"' in dump, "missing effective button layout in policy dump")
    key = '"primer_side_button_layout"'
    compare.require(key in observe and "Settings$Global;->getUriFor(" in observe and
                    "->registerContentObserver(" in observe, "missing layout observer")
    compare.require(key in update and '"click_hold_to_talk"' in update and
                    "Settings$Global;->getString(" in update and "->mPrimerClickHoldToTalk:Z" in update,
                    "missing cached layout update")
    compare.require("->mPrimerClickHoldToTalk:Z" in route and "->clickHoldToTalk:Z" in route and
                    "Landroid/provider/Settings" not in route, "expected cached layout on input")


def check_claim(press):
    beat = method(press, "heartbeat()V")
    claim = method(press, "claimForSystem()V")
    delivery = method(press, "cancelDelivery()V")
    compare.require("->powerHold:Z" in beat and "->claimForSystem()V" in beat and
                    "->stillDown()Z" in beat and "->eligible()Z" in beat, "missing checked system claim")
    compare.require("->claimed:Z" in claim and "->cancelDelivery()V" in claim and
                    '"cancel"' in delivery and "->" + SEND in delivery and
                    "->power:" not in claim + delivery, "system claim must cancel only app delivery")
    for signature in ("cancel()V", "end(ZJ)V"):
        body = method(press, signature)
        compare.require("->power:" in body and "->removeCallbacks(" in body,
                        "missing shutdown disarm in " + signature)


def inspect_class(path, dex, owner):
    return "\n".join(compare.run(
        "java", "-Xmx768m", "-Dinspect=" + owner, "-cp",
        compare.SDK / "cmdline-tools/latest/lib/apkanalyzer-classpath.jar",
        Path(__file__).with_name("Inventory.java"), path, *sorted(dex)))


def encoding_only(old, new):
    # On this pinned pair a single unchanged literal crossed the 16-bit DEX
    # index boundary. All 18 branch/try labels target code after that string.
    # Check the exact widening, including every destination and reference.
    load = '    const-string p1, "mServer already set in setDeviceServer"'
    if old.splitlines().count(load) != 1:
        return False
    widened = old.replace(load, load.replace("const-string ", "const-string/jumbo "))
    expected, count = re.subn(r"(:[a-z_]+_)([0-9a-f]+)\b",
                              lambda m: m[1] + format(int(m[2], 16) + 1, "x"), widened)
    return count == 36 and expected == new


def audit(before, after, resources, framework, focus, actions, midi=None):
    delta = compare.changes(before, after)
    outside, missing = compare.scope("button", delta)
    encoding = []
    if midi is not None and MIDI in outside:
        jar, old, new = midi
        records = [key for key in delta if key.partition("->")[0] == MIDI]
        if jar == HOLD_JAR and records == [MIDI_RECORD] and encoding_only(old, new):
            outside.remove(MIDI)
            encoding.append(MIDI_RECORD)
    # Do not allow other press/observer methods to drift under the broad policy scope.
    for key in delta.keys() - set(OLD + NEW + CHANGED):
        if key.startswith((PRESS + "->", OBSERVER + "->")):
            missing.append("unexpected method change " + key)
    for key in OLD:
        if key not in before or key in after:
            missing.append("remove " + key)
    for key in NEW:
        if key in before or key not in after:
            missing.append("add " + key)
    for key in CHANGED:
        if key not in before or key not in after or key not in delta:
            missing.append("change " + key)
    # Even when the hook has identical bytes its generated callback can have changed.
    renamed = raw.focus_rename(*focus)
    if focus[0] != focus[1] and not renamed:
        missing.append("preserve focus callback through wheel handler")
    for key in PRESERVED:
        if key not in before or key not in after or (key in delta and not (key == raw.HOOKS[1] and renamed)):
            missing.append("preserve " + key)
    blocked = []
    if outside or missing:
        blocked.append("unexpected changes or missing hold-to-talk targets")
    if actions != ("org.primer.book.SIDE_KEY_V2", "org.primer.book.SIDE_KEY_V3"):
        blocked.append("unexpected relay actions")
    if resources:
        blocked.append("JAR resources changed")
    if framework:
        blocked.append("framework resource IDs, names or visibility changed")
    return {"kind": "HOST_INCREMENT_ONLY", "status": "BLOCKED" if blocked else "REVIEW",
            "blocked": blocked, "outside": outside, "missing": missing, "changes": delta,
            "resources": resources, "framework_changes": framework, "focus_rename": renamed,
            "actions": actions, "encoding_only": encoding}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hold", type=Path)
    parser.add_argument("--raw", type=Path, default=Path(".local/increments/host-run/linked/services.jar"))
    parser.add_argument("--stock", type=Path, default=Path(".local/increments/reference-framework-res.apk"))
    parser.add_argument("--framework", required=True, type=Path, help="actual stage 6 build framework-res.apk")
    args = parser.parse_args()
    paths = vars(args)
    hashes = {k: compare.digest(p) for k, p in paths.items()}
    compare.require(hashes["raw"] == PREDECESSOR, "wrong stage 5 predecessor")
    compare.require(hashes["stock"] == compare.STOCK_FRAMEWORK, "wrong archived framework")
    old, old_resources = compare.entries(args.raw)
    new, new_resources = compare.entries(args.hold)
    before, after = compare.inventory(args.raw, old), compare.inventory(args.hold, new)
    check_layout(inspect_class(args.hold, new, POLICY), inspect_class(args.hold, new, OBSERVER))
    press = inspect_class(args.hold, new, PRESS)
    check_claim(press)
    midi = None
    if hashes["hold"] == HOLD_JAR and before.get(MIDI_RECORD) != after.get(MIDI_RECORD):
        midi = (hashes["hold"], method(inspect_class(args.raw, old, MIDI), SERVER),
                method(inspect_class(args.hold, new, MIDI), SERVER))
    report = audit(before, after, compare.changes(old_resources, new_resources),
                   compare.changes(compare.framework(args.stock), compare.framework(args.framework)),
                   (raw.focus_sources(args.raw, old), raw.focus_sources(args.hold, new)),
                   (relay_action(inspect_class(args.raw, old, PRESS)),
                    relay_action(press)), midi=midi)
    compare.require(hashes == {k: compare.digest(p) for k, p in paths.items()}, "input changed during analysis")
    report.update(sha256=hashes, dex={"raw": old, "hold": new})
    print(json.dumps(report, indent=2))
    return 1  # Even an in-scope change requires independent review.


if __name__ == "__main__":
    raise SystemExit(main())
