"""The stage 7 comparison requires the pinned V3 relay and a reviewed V4 delta."""
import json
from pathlib import Path
import unittest

from . import gestures as g, hold
from ..services import gestures as builder


class GestureTest(unittest.TestCase):
    def setUp(self):
        self.before = dict.fromkeys((*g.PRESERVED, *g.CHANGED, *g.OLD), "old")
        self.after = dict.fromkeys(g.PRESERVED, "old")
        self.after.update(dict.fromkeys((*g.CHANGED, *g.NEW), "new"))
        self.focus = ("invoke callback", "callback", "callback calls wheel")
        self.actions = ("org.primer.book.SIDE_KEY_V3", "org.primer.book.SIDE_KEY_V4")

    def audit(self, **extra):
        args = dict(resources={}, framework={}, focus=(self.focus, self.focus), actions=self.actions)
        args.update(extra)
        return g.audit(self.before, self.after, **args)["status"]

    def test_scope_and_pins(self):
        self.assertEqual(g.PREDECESSOR, builder.HOLD[0])
        contract = json.loads((Path(__file__).resolve().parents[3] / "contracts/primerlink-v4.json").read_text())
        self.assertEqual(contract["defaultWire"], g.DEFAULT)
        self.assertEqual(contract["action"], self.actions[1])
        self.assertEqual(self.audit(), "REVIEW")
        self.assertEqual(self.audit(resources={"META-INF/data": []}), "BLOCKED")
        self.assertEqual(self.audit(framework={"layout": []}), "BLOCKED")
        self.assertEqual(self.audit(actions=self.actions[::-1]), "BLOCKED")
        self.assertEqual(self.audit(focus=(self.focus, (*self.focus[:2], "changed"))), "BLOCKED")
        for owner in (hold.PRESS, hold.OBSERVER, hold.MIDI):
            self.after[owner + "->extra()V"] = "unexpected"
            self.assertEqual(self.audit(), "BLOCKED")
            del self.after[owner + "->extra()V"]

    def test_required_delta(self):
        for key in (*g.PRESERVED, *g.CHANGED, *g.NEW):
            with self.subTest(key=key):
                value = self.after.pop(key)
                self.assertEqual(self.audit(), "BLOCKED")
                if key not in g.NEW:
                    self.after[key] = "new" if value == "old" else "old"
                    self.assertEqual(self.audit(), "BLOCKED")
                self.after[key] = value
        for key in g.OLD:
            self.after[key] = "old"
            self.assertEqual(self.audit(), "BLOCKED")
            del self.after[key]

    def test_timeout_preserves_the_physical_link(self):
        def method(name, body):
            return f".method public {name}\n{body}\n.end method\n"

        route = method(g.TIMEOUT_BRIDGE, g.PRESS + "->" + g.TIMEOUT)
        schedule = (f"new-instance v1, {g.TIMEOUT_RUNNER}\n"
                    f"{g.TIMEOUT_RUNNER}-><init>({g.PRESS})V\n"
                    "->postAtTime(Ljava/lang/Runnable;J)V")
        cas = "->compareAndSet(Ljava/lang/Object;Ljava/lang/Object;)Z"
        claim = g.PRESS + "->claimForSystem()V"
        old = route + method("confirmClick()V", schedule)
        old += method(g.TIMEOUT, cas + "\n" + g.PRESS + "->cancel()V")
        body = f""".registers 2
            iget-object v0, p0, {g.PRESS}->this$0:{g.PWM}
            invoke-static {{v0}}, {g.PWM}->-$$Nest$fgetmPrimerDelivered({g.PWM}){g.PRESS}
            move-result-object v0
            if-ne v0, p0, :cond_17
            iget-object v0, p0, {g.PRESS}->this$0:{g.PWM}
            invoke-static {{v0}}, {g.PWM}->-$$Nest$fgetmPrimerClick({g.PWM})Ljava/util/concurrent/atomic/AtomicReference;
            move-result-object v0
            invoke-virtual {{v0}}, Ljava/util/concurrent/atomic/AtomicReference;->get()Ljava/lang/Object;
            move-result-object v0
            if-ne v0, p0, :cond_17
            invoke-virtual {{p0}}, {claim}
            :cond_17
            return-void"""
        # The reviewed stage 7 branch layout, after postAtTime.
        branches = f"""return-void
            :cond_4f
            if-eqz v1, :cond_7c
            iget-wide v0, p0, {g.PRESS}->continueUntil:J
            cmp-long v4, v2, v0
            if-lez v4, :cond_7c
            sub-long v0, v2, v0
            iget-object v4, p0, {g.PRESS}->policy:{g.POLICY}
            iget v4, v4, {g.POLICY}->confirmLimitMs:I
            int-to-long v4, v4
            cmp-long v0, v0, v4
            if-lez v0, :cond_63
            goto :goto_7c
            :cond_63
            iget-object v0, p0, {g.PRESS}->this$0:{g.PWM}
            invoke-static {{v0}}, {g.PWM}->-$$Nest$fgetmPrimerClick({g.PWM})Ljava/util/concurrent/atomic/AtomicReference;
            move-result-object v0
            const/4 v1, 0x0
            invoke-virtual {{v0, p0, v1}}, Ljava/util/concurrent/atomic/AtomicReference;->compareAndSet(Ljava/lang/Object;Ljava/lang/Object;)Z
            move-result v0
            if-nez v0, :cond_71
            goto :goto_8b
            :cond_71
            iget-object v0, p0, {g.PRESS}->this$0:{g.PWM}
            invoke-static {{v0, v1}}, {g.PWM}->-$$Nest$fputmPrimerDelivered({g.PWM}{g.PRESS})V
            const-string v0, "confirm"
            invoke-virtual {{p0, v0, v2, v3}}, {g.PRESS}->send(Ljava/lang/String;J)V
            return-void
            :cond_7c
            :goto_7c
            iget-object v0, p0, {g.PRESS}->this$0:{g.PWM}
            invoke-static {{v0}}, {g.PWM}->-$$Nest$fgetmPrimerClick({g.PWM})Ljava/util/concurrent/atomic/AtomicReference;
            move-result-object v0
            invoke-virtual {{v0}}, Ljava/util/concurrent/atomic/AtomicReference;->get()Ljava/lang/Object;
            move-result-object v0
            if-ne v0, p0, :cond_8b
            invoke-virtual {{p0}}, {g.PRESS}->claimForSystem()V
            :cond_8b
            :goto_8b
            return-void"""
        current = route + method("confirmClick()V", schedule + "\n" + branches)
        current += method(g.TIMEOUT, body)
        g.check_timeout(old, current)
        for bad in (old, current.replace("if-ne", "if-eq", 1), current.replace(":cond_17", ":cond_18", 1),
                    current.replace("->get()", "->getAndSet()"), current.replace(claim, "->cancel()V"),
                    current.replace("return-void", cas + "\nreturn-void"), current.replace(g.TIMEOUT_RUNNER, "other"),
                    current.replace("goto :goto_7c", "goto :cond_63"),
                    current.replace("if-eqz v1, :cond_7c", "if-eqz v1, :cond_63"),
                    current.replace("if-lez v4, :cond_7c", "if-lez v4, :cond_71"),
                    current.replace("if-ne v0, p0, :cond_8b", "if-eq v0, p0, :cond_8b"),
                    current.replace("if-nez v0, :cond_71", "if-eqz v0, :cond_71"),
                    current.replace(schedule, "goto :cond_63\n" + schedule)):
            with self.assertRaises(ValueError):
                g.check_timeout(old, bad)

    def test_wire_and_sender_must_be_in_send(self):
        strings = (self.actions[1], "phase", "down", "at", "policy", "previousDown", "continueUntil")
        lines = [f'const-string v1, "{value}"' for value in strings]
        lines.extend(["->policy:" + g.POLICY, "->wire:Ljava/lang/String;", "->setPackage(",
                      "0x50000000", "->setShareIdentityEnabled(Z)", "->sendBroadcastAsUser("])
        lines.extend(["->putExtra(Ljava/lang/String;Ljava/lang/String;)"] * 2)
        lines.extend(["->putExtra(Ljava/lang/String;J)"] * 4)

        def check(body):
            return g.relay_action(".method public " + hold.SEND + "\n" + "\n".join(body) + "\n.end method")

        self.assertEqual(check(lines), self.actions[1])
        for i in range(len(lines)):
            with self.subTest(i=i), self.assertRaises(ValueError):
                check(lines[:i] + lines[i+1:])
        with self.assertRaises(ValueError):
            check(lines + ['const-string v1, "layout"'])

    def test_policy_snapshot_and_checked_sleep(self):
        def method(name, body):
            return f".method public {name}\n{body}\n.end method\n"

        key = '"primer_side_button_policy"'
        cache = "->mPrimerGesturePolicy:" + g.POLICY
        observer = method("observe()V", key + " Settings$Global;->getUriFor( ->registerContentObserver(")
        pwm = method("updateSettings()V", key + " Settings$Global;->getString( ->" + g.PARSE + " " + cache)
        pwm += method(hold.ROUTE, cache + " ->policy:" + g.POLICY + " ->ordinal:I")
        pwm += method(hold.DUMP, '"mPrimerSideButtonPolicy=" ' + cache + " ->wire:Ljava/lang/String;")
        policy = f'.field final wire:Ljava/lang/String;\n"{g.DEFAULT}"'
        press = method("begin(" + g.PRESS + ")V", "->powerPress:I ->ordinal:I ->dispatchMs:I ->firstSampleMs:I")
        press += method("end(ZJ)V", "->power: ->removeCallbacks( ->consumeClicks:I ->sleepClicks:I "
                        "->claimForSystem()V ->physicalState(I)Z ->eligible()Z goToSleep(")
        press += method("heartbeat()V", "->powerHold:Z ->claimForSystem()V ->stillDown()Z ->eligible()Z")
        press += method("claimForSystem()V", "->claimed:Z ->cancelDelivery()V")
        press += method("cancelDelivery()V", '"cancel" ->' + hold.SEND)
        press += method("cancel()V", "->power: ->removeCallbacks(")
        g.check_policy(pwm, observer, policy, press)
        for broken in (pwm.replace("->ordinal:I", "Landroid/provider/Settings ->ordinal:I"),
                       pwm.replace(cache, ""), pwm.replace(g.PARSE, "")):
            with self.assertRaises(ValueError):
                g.check_policy(broken, observer, policy, press)
        for missing in ("->sleepClicks:I", "->physicalState(I)Z", "goToSleep(", "->powerPress:I"):
            with self.assertRaises(ValueError):
                g.check_policy(pwm, observer, policy, press.replace(missing, ""))
        with self.assertRaises(ValueError):
            g.check_policy(pwm, observer, policy.replace("final ", ""), press)
