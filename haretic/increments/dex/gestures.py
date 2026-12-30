"""Offline HOST comparison of stage 7 against the pinned stage 6 hold relay."""
import argparse
import json
from pathlib import Path
import re

if __package__:
    from . import compare, hold, raw
else:
    import compare
    import hold
    import raw


PREDECESSOR = hold.HOLD_JAR
PWM = hold.POLICY
PRESS = hold.PRESS
POLICY = raw.voice.PWM + "$PrimerGesturePolicy;"
PARSE = "parse(Ljava/lang/String;)" + POLICY
TIMEOUT = "lambda$confirmClick$0()V"
TIMEOUT_BRIDGE = "$r8$lambda$Y5RdYLnZMLIZ5OA9bUHCosVf5RI(" + PRESS + ")V"
TIMEOUT_RUNNER = PRESS[:-1] + "$$ExternalSyntheticLambda3;"
DEFAULT = "350,350,50,300,250,450,1000,10000,3000,1000,350,2500,1000,1,2,0,0"
OLD = (hold.CTOR + "Z)V",)
NEW = (POLICY, POLICY + "->" + PARSE, hold.CTOR + POLICY + "I)V")
CHANGED = (PWM, PRESS, PWM + "->" + hold.ROUTE, PWM + "->" + hold.DUMP,
           PWM + "->updateSettings()V", hold.OBSERVER + "->observe()V",
           PRESS + "->" + hold.SEND, PRESS + "->begin(" + PRESS + ")V",
           PRESS + "->heartbeat()V", PRESS + "->end(ZJ)V", PRESS + "->confirmClick()V",
           PRESS + "->claimForSystem()V", PRESS + "->" + TIMEOUT)
PRESERVED = raw.HOOKS + (TIMEOUT_RUNNER, TIMEOUT_RUNNER + "->run()V",
                        PRESS + "->" + TIMEOUT_BRIDGE) + tuple(PRESS + "->" + signature for signature in (
    "stillDown()Z", "eligible()Z", "physicalState(I)Z", "sameDevice(Landroid/view/InputDevice;)Z",
    "cancel()V", "cancelDelivery()V", "shutdown()V"))


def relay_action(press):
    action = hold.relay_action(press)
    send = hold.method(press, hold.SEND)
    strings = re.findall(r'const-string(?:/jumbo)? \w+, "([^"]+)"', send)
    extras = ("phase", "down", "at", "policy", "previousDown", "continueUntil")
    compare.require(all(strings.count(key) == 1 for key in extras) and "layout" not in strings
                    and "->policy:" + POLICY in send and "->wire:Ljava/lang/String;" in send
                    and send.count("->putExtra(Ljava/lang/String;Ljava/lang/String;)") == 2
                    and send.count("->putExtra(Ljava/lang/String;J)") == 4,
                    "missing V4 policy snapshot or event extras")
    compare.require("->setPackage(" in send and "0x50000000" in send and
                    "->setShareIdentityEnabled(Z)" in send and "->sendBroadcastAsUser(" in send,
                    "missing registered receiver, foreground or sender identity checks")
    return action


def check_timeout(previous, current):
    """Check the guarded callback and its exact R8 dispatch path from the pinned V3 JAR."""
    for press in (previous, current):
        confirm = hold.method(press, "confirmClick()V")
        compare.require(len(re.findall(r"new-instance v\d+, " + re.escape(TIMEOUT_RUNNER), confirm)) == 1 and
                        confirm.count(TIMEOUT_RUNNER + "-><init>(" + PRESS + ")V") == 1 and
                        "->postAtTime(Ljava/lang/Runnable;J)" in confirm,
                        "missing scheduled confirmation timeout")
        bridge = hold.method(press, TIMEOUT_BRIDGE)
        compare.require(PRESS + "->" + TIMEOUT in bridge, "wrong confirmation timeout callback")
    old = hold.method(previous, TIMEOUT)
    new = hold.method(current, TIMEOUT)
    compare.require("->compareAndSet(Ljava/lang/Object;Ljava/lang/Object;)Z" in old and
                    PRESS + "->cancel()V" in old, "unexpected stage 6 timeout")
    # Both identity tests must bypass the claim on mismatch. Match the whole
    # callback so a second write, an extra cancel or a fall-through cannot pass.
    instructions = [line.strip() for line in new.splitlines() if line.strip()]
    compare.require(len(instructions) == 14, "unexpected timeout instructions")
    target = instructions[-2]
    owner = f"iget-object v0, p0, {PRESS}->this$0:{PWM}"
    getter = f"invoke-static {{v0}}, {PWM}->-$$Nest$fgetmPrimer"
    reference = "Ljava/util/concurrent/atomic/AtomicReference;"
    expected = [
        ".registers 2",
        owner, getter + f"Delivered({PWM}){PRESS}", "move-result-object v0",
        "if-ne v0, p0, " + target,
        owner, getter + f"Click({PWM}){reference}", "move-result-object v0",
        f"invoke-virtual {{v0}}, {reference}->get()Ljava/lang/Object;", "move-result-object v0",
        "if-ne v0, p0, " + target,
        f"invoke-virtual {{p0}}, {PRESS}->claimForSystem()V", target, "return-void",
    ]
    compare.require(re.fullmatch(r":cond_[0-9a-f]+", target) and instructions == expected,
                    "timeout must claim the matching press and retain the physical predecessor")
    confirm = hold.method(current, "confirmClick()V")
    claim = PRESS + "->claimForSystem()V"
    # R8 places the ambiguous case *after* the successful return. Check the
    # destinations of the three rejection paths and the two guarded exits.
    compare.require(confirm.count(claim) == 1 and confirm.count("->compareAndSet(") == 1 and
                    "->cancel()V" not in confirm, "unexpected confirmation side effects")
    lines = [line.strip() for line in confirm.splitlines() if line.strip()]
    click = [owner, getter + f"Click({PWM}){reference}", "move-result-object v0"]
    tail = [
        "return-void", ":cond_4f", "if-eqz v1, :cond_7c",
        f"iget-wide v0, p0, {PRESS}->continueUntil:J", "cmp-long v4, v2, v0",
        "if-lez v4, :cond_7c", "sub-long v0, v2, v0",
        f"iget-object v4, p0, {PRESS}->policy:{POLICY}", f"iget v4, v4, {POLICY}->confirmLimitMs:I",
        "int-to-long v4, v4", "cmp-long v0, v0, v4", "if-lez v0, :cond_63", "goto :goto_7c",
        ":cond_63", *click, "const/4 v1, 0x0",
        f"invoke-virtual {{v0, p0, v1}}, {reference}->compareAndSet(Ljava/lang/Object;Ljava/lang/Object;)Z",
        "move-result v0", "if-nez v0, :cond_71", "goto :goto_8b", ":cond_71", owner,
        f"invoke-static {{v0, v1}}, {PWM}->-$$Nest$fputmPrimerDelivered({PWM}{PRESS})V",
        'const-string v0, "confirm"', f"invoke-virtual {{p0, v0, v2, v3}}, {PRESS}->send(Ljava/lang/String;J)V",
        "return-void", ":cond_7c", ":goto_7c", *click,
        f"invoke-virtual {{v0}}, {reference}->get()Ljava/lang/Object;", "move-result-object v0",
        "if-ne v0, p0, :cond_8b", f"invoke-virtual {{p0}}, {claim}",
        ":cond_8b", ":goto_8b", "return-void",
    ]
    compare.require(lines[-len(tail):] == tail and
                    not any(re.search(r":(?:goto_7c|cond_(?:63|71|7c))$", s) for s in lines[:-len(tail)]),
                    "ambiguous confirmation must bypass CAS and claim only the matching click")


def check_policy(pwm, observer, policy, press):
    observe = hold.method(observer, "observe()V")
    update = hold.method(pwm, "updateSettings()V")
    route = hold.method(pwm, hold.ROUTE)
    dump = hold.method(pwm, hold.DUMP)
    setting = '"primer_side_button_policy"'
    cached = "->mPrimerGesturePolicy:" + POLICY
    compare.require(setting in observe and "Settings$Global;->getUriFor(" in observe and
                    "->registerContentObserver(" in observe, "missing policy observer")
    compare.require(setting in update and "Settings$Global;->getString(" in update and
                    "->" + PARSE in update and cached in update, "missing cached policy update")
    compare.require(cached in route and "->policy:" + POLICY in route and "->ordinal:I" in route and
                    "Landroid/provider/Settings" not in route, "expected cached policy on input")
    compare.require(dump.count('"mPrimerSideButtonPolicy="') == 1 and cached in dump and
                    "->wire:Ljava/lang/String;" in dump, "missing effective gesture policy in dump")
    compare.require('"' + DEFAULT + '"' in policy and
                    re.search(r"^\.field .*\bfinal wire:Ljava/lang/String;$", policy, re.M),
                    "wrong default or mutable wire")
    begin = hold.method(press, "begin(" + PRESS + ")V")
    end = hold.method(press, "end(ZJ)V")
    compare.require("->powerPress:I" in begin and "->ordinal:I" in begin and
                    "->dispatchMs:I" in begin and "->firstSampleMs:I" in begin,
                    "missing policy-based power, dispatch or physical sample timing")
    compare.require("->consumeClicks:I" in end and "->sleepClicks:I" in end and
                    "->claimForSystem()V" in end and "->physicalState(I)Z" in end and
                    "->eligible()Z" in end and "goToSleep(" in end,
                    "missing checked system click claim")
    hold.check_claim(press)


def audit(before, after, resources, framework, focus, actions):
    delta = compare.changes(before, after)
    outside, missing = compare.scope("button", delta)
    # Check actual method changes in addition to the class boundary.
    for key in OLD:
        if key not in before or key in after:
            missing.append("remove " + key)
    for key in NEW:
        if key in before or key not in after:
            missing.append("add " + key)
    for key in CHANGED:
        if key not in before or key not in after or key not in delta:
            missing.append("change " + key)
    renamed = raw.focus_rename(*focus)
    if focus[0] != focus[1] and not renamed:
        missing.append("preserve focus callback through wheel handler")
    for key in PRESERVED:
        if key not in before or key not in after or (key in delta and not (key == raw.HOOKS[1] and renamed)):
            missing.append("preserve " + key)
    for key in sorted(delta.keys() - set(OLD + NEW + CHANGED + PRESERVED)):
        if key.startswith((PRESS + "->", hold.OBSERVER + "->")):
            missing.append("unexpected method change " + key)
    blocked = []
    if outside or missing:
        blocked.append("unexpected changes or missing gesture targets")
    if actions != ("org.primer.book.SIDE_KEY_V3", "org.primer.book.SIDE_KEY_V4"):
        blocked.append("unexpected relay actions")
    if resources:
        blocked.append("JAR resources changed")
    if framework:
        blocked.append("framework resource IDs, names or visibility changed")
    return {"kind": "HOST_INCREMENT_ONLY", "status": "BLOCKED" if blocked else "REVIEW",
            "blocked": blocked, "outside": outside, "missing": missing, "changes": delta,
            "resources": resources, "framework_changes": framework, "focus_rename": renamed,
            "actions": actions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gestures", type=Path)
    parser.add_argument("--hold", type=Path, default=Path(".local/hold-build/results/hold/services.jar"))
    parser.add_argument("--stock", type=Path, default=Path(".local/increments/reference-framework-res.apk"))
    parser.add_argument("--framework", required=True, type=Path, help="actual stage 7 build framework-res.apk")
    args = parser.parse_args()
    paths = vars(args)
    hashes = {k: compare.digest(p) for k, p in paths.items()}
    compare.require(hashes["hold"] == PREDECESSOR, "wrong stage 6 predecessor")
    compare.require(hashes["stock"] == compare.STOCK_FRAMEWORK, "wrong archived framework")
    old, old_resources = compare.entries(args.hold)
    new, new_resources = compare.entries(args.gestures)
    before, after = compare.inventory(args.hold, old), compare.inventory(args.gestures, new)
    previous = hold.inspect_class(args.hold, old, PRESS)
    press = hold.inspect_class(args.gestures, new, PRESS)
    check_timeout(previous, press)
    check_policy(hold.inspect_class(args.gestures, new, PWM),
                 hold.inspect_class(args.gestures, new, hold.OBSERVER),
                 hold.inspect_class(args.gestures, new, POLICY), press)
    report = audit(before, after, compare.changes(old_resources, new_resources),
                   compare.changes(compare.framework(args.stock), compare.framework(args.framework)),
                   (raw.focus_sources(args.hold, old), raw.focus_sources(args.gestures, new)),
                   (hold.relay_action(previous), relay_action(press)))
    compare.require(hashes == {k: compare.digest(p) for k, p in paths.items()}, "input changed during analysis")
    report.update(sha256=hashes, dex={"hold": old, "gestures": new})
    print(json.dumps(report, indent=2))
    return 1  # A scoped change still requires review.


if __name__ == "__main__":
    raise SystemExit(main())
