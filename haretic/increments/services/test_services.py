"""Host fixtures only. No invocation of the Android build or /work mutation."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from haretic.increments.services import services as s
from haretic.increments.services import gestures, hold, raw, voice, watchdog


HOLD_MARKERS = (b"primer_side_button_layout", b"layout", b"hold_to_talk", b"click_hold_to_talk",
                b"claimForSystem", b"cancelDelivery", b"mPrimerSideButtonLayout=")
GESTURES_MARKERS = (b"primer_side_button_policy", b"policy", b"claimForSystem", b"cancelDelivery",
                    b"mPrimerSideButtonPolicy=", b"ordinal", b"wire")
GESTURES_CLASS = b"Lcom/android/server/policy/PhoneWindowManager$PrimerGesturePolicy;"


def dex_strings(values):
    return b"".join(bytes([len(value)]) + value + b"\0" for value in values)


class ServicesTest(unittest.TestCase):
    def test_feature_declarations(self):
        with tempfile.TemporaryDirectory() as tmp:
            android = Path(tmp).resolve()
            device = android / "device/rabbit/r1"
            xml = device / s.FEATURES
            xml.parent.mkdir(parents=True)
            xml.write_text("stock")
            s.git(device, "init", "-q")
            s.git(device, "add", ".")
            s.git(device, "-c", "user.name=Fixture", "-c", "user.email=test@example.org",
                  "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
            with patch.object(s, "DEVICE_REV", s.git(device, "rev-parse", "HEAD").decode().strip()), \
                    patch.object(s, "COLD_FEATURES", s.sha(b"offline")), \
                    patch.object(s, "UPSTREAM_FEATURES", s.sha(b"stock")):
                xml.write_text("unknown")
                with self.assertRaises(ValueError):
                    s.feature_input(android, restore=True)
                self.assertEqual(xml.read_text(), "unknown")
                xml.write_text("offline")
                self.assertEqual(s.feature_input(android), s.COLD_FEATURES)
                with self.assertRaisesRegex(ValueError, "stripped hardware"):
                    s.compile_services(android, [])
                self.assertEqual(s.feature_input(android, restore=True), s.UPSTREAM_FEATURES)
                self.assertEqual(xml.read_text(), "stock")
                xml.write_text("offline")
                s.git(device, "add", s.FEATURES)
                with self.assertRaises(ValueError):
                    s.feature_input(android, restore=True)

    def test_markers(self):
        with tempfile.TemporaryDirectory() as tmp:
            jar = Path(tmp) / "services.jar"
            for data, button, ok in (
                (b"", False, True),
                (b"", True, False),
                (b"org.primer.book SIDE_CLICK", True, True),
                (b"org.primer.book SIDE_CLICK", False, False),
                (b"org.primer.book SIDE_CLICK PrimerWatchdog", True, False),
            ):
                with zipfile.ZipFile(jar, "w") as z:
                    z.writestr("classes.dex", b"dex\n039\0PhoneWindowManager;")
                    z.writestr("classes2.dex", b"dex\n039\0" + data)
                if ok:
                    self.assertEqual(len(s.dex_hashes(jar, button)), 2)
                else:
                    with self.assertRaises(ValueError):
                        s.dex_hashes(jar, button)

    def test_linked_button_requires_every_wire_marker(self):
        markers = (b"PhoneWindowManager; org.primer.book.SIDE_KEY_V2 mtk-pmic-keys mt6779-keypad "
                   b"setShareIdentityEnabled getScanCodeState Lcom/android/server/wm/PrimerWatchdog; "
                   b"Lcom/android/server/wm/RebootGuard; mPrimerWatchdog PrimerRecovery "
                   b"primer-recovery-attempted previousDown continueUntil confirm")
        with tempfile.TemporaryDirectory() as tmp:
            jar = Path(tmp) / "services.jar"
            for missing in (b"", b"_V2", b"previousDown", b"continueUntil", b"confirm"):
                with self.subTest(missing=missing), zipfile.ZipFile(jar, "w") as z:
                    z.writestr("classes.dex", b"dex\n039\0" + markers.replace(missing, b""))
                if not missing:
                    self.assertTrue(s.dex_hashes(jar, True, watchdog=True, raw=True))
                else:
                    with self.assertRaisesRegex(ValueError, "markers"):
                        s.dex_hashes(jar, True, watchdog=True, raw=True)

            v3 = markers.replace(b"SIDE_KEY_V2", b"SIDE_KEY_V3")
            for missing in HOLD_MARKERS:
                data = v3 + dex_strings(v for v in HOLD_MARKERS if v != missing)
                with zipfile.ZipFile(jar, "w") as z:
                    z.writestr("classes.dex", b"dex\n039\0" + data)
                with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, "markers"):
                    s.dex_hashes(jar, True, watchdog=True, hold=True)
            v3 += dex_strings(HOLD_MARKERS)
            for extra in (b"", b" SIDE_CLICK", b" SIDE_VOICE", b" org.primer.book.SIDE_KEY_V2"):
                with zipfile.ZipFile(jar, "w") as z:
                    z.writestr("classes.dex", b"dex\n039\0" + v3 + extra)
                with self.assertRaisesRegex(ValueError, "markers"):
                    s.dex_hashes(jar, True, watchdog=True, raw=True)
                if extra:
                    with self.assertRaisesRegex(ValueError, "markers"):
                        s.dex_hashes(jar, True, watchdog=True, hold=True)
                else:
                    self.assertTrue(s.dex_hashes(jar, True, watchdog=True, hold=True))
            v4 = markers.replace(b"SIDE_KEY_V2", b"SIDE_KEY_V4") + GESTURES_CLASS
            v4 += dex_strings(GESTURES_MARKERS)
            for missing in (*GESTURES_MARKERS, GESTURES_CLASS, b"_V4"):
                with self.subTest(missing=missing), zipfile.ZipFile(jar, "w") as z:
                    z.writestr("classes.dex", b"dex\n039\0" + v4.replace(missing, b""))
                with self.assertRaisesRegex(ValueError, "markers"):
                    s.dex_hashes(jar, True, watchdog=True, gestures=True)
            for extra in (b"", b" SIDE_CLICK", b" SIDE_VOICE", b" org.primer.book.SIDE_KEY_V2",
                          b" org.primer.book.SIDE_KEY_V3"):
                with zipfile.ZipFile(jar, "w") as z:
                    z.writestr("classes.dex", b"dex\n039\0" + v4 + extra)
                if extra:
                    with self.assertRaisesRegex(ValueError, "markers"):
                        s.dex_hashes(jar, True, watchdog=True, gestures=True)
                else:
                    self.assertTrue(s.dex_hashes(jar, True, watchdog=True, gestures=True))

    def test_disposable_restore(self):
        source = s.HERE.parents[2] / ".local/framework/PhoneWindowManager.java"
        if not source.exists():
            self.skipTest("No cached upstream policy")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            policy = root / s.POLICY
            policy.parent.mkdir(parents=True)
            policy.write_bytes(source.read_bytes())
            wm = policy.parents[1] / "wm"
            wm.mkdir()
            tracked = wm / "Tracked.java"
            tracked.write_text("original")
            s.git(root, "init", "-q")
            s.git(root, "add", ".")
            s.git(root, "-c", "user.name=Fixture", "-c", "user.email=test@example.org",
                  "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
            tracked.write_text("changed")
            cold = {}
            for path in [tracked, wm / "PrimerWatchdog.java", wm / "RebootGuard.java"]:
                path.write_text("changed")
                cold[str(path.relative_to(root))] = s.sha(path.read_bytes())
            with patch.object(s, "REV", s.git(root, "rev-parse", "HEAD").decode().strip()), \
                    patch.object(s, "COLD", cold):
                tracked.write_text("unexpected")
                with self.assertRaises(ValueError):
                    s.restore(root)
                self.assertEqual(tracked.read_text(), "unexpected")
                tracked.write_text("changed")
                s.restore(root)
                self.assertEqual(tracked.read_text(), "original")
                s.git(root, "apply", s.PATCH)
                s.verify(root, "button")
                policy.write_bytes(policy.read_bytes() + b"// unexpected")
                with self.assertRaises(ValueError):
                    s.verify(root, "button")


class WatchdogBuildTest(unittest.TestCase):
    def mock(self, name, *args, **kwargs):
        replacement = patch.object(s, name, *args, **kwargs)
        self.addCleanup(replacement.stop)
        return replacement.start()

    def setUp(self):
        cache = s.HERE.parents[2] / ".local/framework"
        if not all((cache / Path(name).name).is_file() for name in (s.ATM, s.POLICY)):
            self.skipTest("No cached upstream framework sources")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.android = Path(tmp.name).resolve()
        self.root = self.android / "frameworks/base"
        self.live = self.android / "out/target/product/r1/system/framework"
        self.result = self.android / "results"
        self.result.mkdir()
        for name in (s.ATM, s.POLICY):
            path = self.root / name
            path.parent.mkdir(parents=True)
            path.write_bytes((cache / path.name).read_bytes())
        s.git(self.root, "init", "-q")
        s.git(self.root, "add", ".")
        s.git(self.root, "-c", "user.name=Fixture", "-c", "user.email=test@example.org",
              "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
        self.mock("REV", s.git(self.root, "rev-parse", "HEAD").decode().strip())
        self.mock("check_dependency")
        self.compile = self.mock("compile_services", side_effect=self.fake_compile)
        base = s.build(self.android, self.result, "baseline")
        s.git(self.root, "apply", s.PATCH)
        button = s.build(self.android, self.result, "button")
        self.comparison = self.result / "comparison.json"
        self.comparison.write_text(json.dumps({
            "revision": s.REV, "baseline": base, "button": button, "changed": list(s.OUTPUTS),
        }))
        self.compile.reset_mock()

    def fake_compile(self, cwd, outputs):
        changes = s.git(self.root, "diff", "--name-only").decode().splitlines()
        state = "baseline"
        if s.POLICY in changes:
            state = "button"
        if s.ATM in changes:
            state = "watchdog"
        markers = b"PhoneWindowManager;"
        if state != "baseline":
            markers += b"org.primer.book SIDE_CLICK"
        if state == "watchdog":
            markers += (b"Lcom/android/server/wm/PrimerWatchdog; Lcom/android/server/wm/RebootGuard; "
                        b"mPrimerWatchdog PrimerRecovery primer-recovery-attempted")
        if b"SIDE_VOICE" in (self.root / s.POLICY).read_bytes():
            state = "voice"
            markers += b"org.primer.book.SIDE_VOICE mtk-pmic-keys mt6779-keypad setShareIdentityEnabled"
        if b"SIDE_KEY" in (self.root / s.POLICY).read_bytes():
            state = "raw"
            markers = markers.replace(b"SIDE_CLICK", b"org.primer.book.SIDE_KEY_V2")
            markers += b" previousDown continueUntil confirm"
            markers += b" mtk-pmic-keys mt6779-keypad setShareIdentityEnabled getScanCodeState"
        if b"SIDE_KEY_V3" in (self.root / s.POLICY).read_bytes():
            state = "hold"
            markers = markers.replace(b"SIDE_KEY_V2", b"SIDE_KEY_V3")
            source = (self.root / s.POLICY).read_bytes()
            markers += dex_strings(v for v in HOLD_MARKERS if v in source)
        if b"SIDE_KEY_V4" in (self.root / s.POLICY).read_bytes():
            state = "gestures"
            markers = markers.replace(b"SIDE_KEY_V2", b"SIDE_KEY_V4")
            source = (self.root / s.POLICY).read_bytes()
            markers += GESTURES_CLASS + dex_strings(v for v in GESTURES_MARKERS if v in source)
        for name in outputs:
            path = cwd / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == ".jar":
                with zipfile.ZipFile(path, "w") as jar:
                    jar.writestr("classes.dex", b"dex\n039\0" + markers)
            else:
                path.write_text(state)

    def test_third_build(self):
        previous = self.comparison.read_bytes()
        watchdog.run(self.android, self.result, False)
        self.compile.assert_not_called()
        s.verify(self.root, "button")
        with patch("builtins.print"):
            watchdog.run(self.android, self.result, True)
        self.compile.assert_called_once()
        s.verify(self.root, "watchdog")
        self.assertEqual(self.comparison.read_bytes(), previous)
        report = json.loads((self.result / "watchdog.json").read_text())
        self.assertEqual(report["button"], json.loads(previous)["button"])
        self.assertEqual(report["changed"], list(s.OUTPUTS))
        self.assertEqual(report["watchdog"]["files"], {
            name: s.sha((self.result / "watchdog" / name).read_bytes()) for name in s.OUTPUTS
        })
        with self.assertRaises(ValueError):
            watchdog.run(self.android, self.result, True)

    def test_preflight_rejects_wrong_inputs(self):
        for path in (self.comparison, self.result / "baseline/services.jar.prof",
                     self.result / "button/services.jar.prof", self.live / "services.jar.prof"):
            with self.subTest(path=path):
                previous = path.read_bytes()
                path.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    watchdog.run(self.android, self.result, True)
                path.write_bytes(previous)
        with patch.object(s, "WATCHDOG_FILES", {
            **s.WATCHDOG_FILES, str(s.WM / "PrimerWatchdog.java"): s.HEARTBEAT.with_name("PrimerWatchdog.java"),
        }):
            with self.assertRaises(ValueError):
                watchdog.run(self.android, self.result, True)
        self.compile.assert_not_called()
        s.verify(self.root, "button")

    def test_postbuild_rejects_wrong_source_or_stale_jar(self):
        old = (self.live / "services.jar").read_bytes()
        self.compile.side_effect = lambda *args, **kwargs: (self.live / "services.jar").write_bytes(old)
        with self.assertRaisesRegex(ValueError, "markers"):
            watchdog.run(self.android, self.result, True)
        self.assertFalse((self.result / "watchdog.json").exists())
        (self.root / s.WM / "FallbackTest.java").write_text("unexpected")
        with self.assertRaisesRegex(ValueError, "mismatched paths"):
            s.verify(self.root, "watchdog")

    def prepare_voice(self):
        with patch("builtins.print"):
            watchdog.run(self.android, self.result, True)
        self.compile.reset_mock()
        self.mock("feature_input", return_value=s.UPSTREAM_FEATURES)
        pins = {name: tuple(s.sha((self.result / name / file).read_bytes()) for file in s.OUTPUTS[:2])
                for name in voice.ACCEPTED}
        mocked = patch.object(voice, "ACCEPTED", pins)
        self.addCleanup(mocked.stop)
        mocked.start()

    def prepare_raw(self):
        self.prepare_voice()
        with patch("builtins.print"):
            voice.run(self.android, self.result, True)
        self.compile.reset_mock()
        pins = tuple(s.sha((self.result / "voice" / file).read_bytes()) for file in s.OUTPUTS[:2])
        mocked = patch.object(raw, "VOICE", pins)
        self.addCleanup(mocked.stop)
        mocked.start()

    def prepare_hold(self):
        self.prepare_raw()
        with patch("builtins.print"):
            raw.run(self.android, self.result, True)
        self.compile.reset_mock()
        (self.android / "out/.ninja_log").write_text("# ninja log v5\n")
        pins = tuple(s.sha((self.result / "raw" / file).read_bytes()) for file in s.OUTPUTS[:2])
        mocked = patch.multiple(hold, RAW=pins, RAW_REPORT=s.sha((self.result / "raw.json").read_bytes()))
        self.addCleanup(mocked.stop)
        mocked.start()

    def test_hold_build_preserves_warm_inputs(self):
        self.prepare_hold()
        previous = (self.result / "raw.json").read_bytes()
        with patch("builtins.print"):
            hold.run(self.android, self.result, False)
            self.compile.assert_not_called()
            s.verify(self.root, "raw")
            self.assertFalse((self.result / "hold").exists())
            hold.run(self.android, self.result, True)
        self.compile.assert_called_once()
        s.verify(self.root, "hold")
        self.assertEqual((self.result / "raw.json").read_bytes(), previous)
        report = json.loads((self.result / "hold.json").read_text())
        self.assertEqual(report["raw"], json.loads(previous)["raw"])
        self.assertEqual(report["hold"]["policy"], s.HOLD_POLICY)
        self.assertEqual(report["inputs"], {"hold-to-talk.patch": hold.PATCH_HASH})
        with self.assertRaises(ValueError):
            hold.run(self.android, self.result, True)

    def prepare_gestures(self):
        self.prepare_hold()
        # The fake compiler produces deterministic stage labels for non-JAR files.
        with patch("builtins.print"):
            hold.run(self.android, self.result, True)
        pins = tuple(s.sha((self.result / "hold" / file).read_bytes()) for file in s.OUTPUTS[:2])
        mocked = patch.object(gestures, "HOLD", pins)
        self.addCleanup(mocked.stop)
        mocked.start()
        self.compile.reset_mock()

    def test_gestures_from_hold_and_retry(self):
        self.prepare_gestures()
        previous = (self.result / "hold.json").read_bytes()
        gestures.run(self.android, self.result, False, "hold")
        self.compile.assert_not_called()
        s.verify(self.root, "hold")
        self.compile.side_effect = RuntimeError("compiler failed")
        with self.assertRaisesRegex(RuntimeError, "compiler failed"):
            gestures.run(self.android, self.result, True, "hold")
        self.assertFalse((self.result / "gestures.json").exists())
        self.compile.reset_mock()
        self.compile.side_effect = self.fake_compile
        with patch("builtins.print"):
            gestures.run(self.android, self.result, True, "gestures")
        self.compile.assert_called_once()
        s.verify(self.root, "gestures")
        self.assertEqual((self.result / "hold.json").read_bytes(), previous)
        report = json.loads((self.result / "gestures.json").read_text())
        self.assertEqual(report["hold"], json.loads(previous)["hold"])
        self.assertEqual(report["gestures"]["policy"], s.GESTURES_POLICY)
        self.assertEqual(report["inputs"], {"gestures.patch": gestures.PATCH_HASH})
        self.assertEqual(len(list(self.result.glob("failed-gestures-*/gestures"))), 1)
        with self.assertRaises(ValueError):
            gestures.run(self.android, self.result, True, "gestures")

    def test_gestures_rejects_unverified_inputs(self):
        self.prepare_gestures()
        for field, value in (("HOLD", hold.RAW), ("PATCH_HASH", hold.PATCH_HASH)):
            with self.subTest(field=field), patch.object(gestures, field, value), self.assertRaises(ValueError):
                gestures.run(self.android, self.result, True, "hold")
        for path in (self.result / "hold.json", self.result / "hold/services.jar.prof",
                     self.result / "raw.json", self.live / "oat/arm64/services.vdex", self.root / s.POLICY):
            with self.subTest(path=path):
                previous = path.read_bytes()
                path.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    gestures.run(self.android, self.result, True, "hold")
                path.write_bytes(previous)
        self.compile.assert_not_called()
        s.verify(self.root, "hold")

    def test_gestures_from_raw_rejects_wrong_intermediate_pair(self):
        self.prepare_hold()
        with patch("builtins.print"):
            gestures.run(self.android, self.result, False)
            self.compile.assert_not_called()
            with self.assertRaisesRegex(ValueError, "Unrecognized stage 6"):
                gestures.run(self.android, self.result, True)
        self.compile.assert_called_once()
        s.verify(self.root, "hold")
        self.assertFalse((self.result / "gestures").exists())

    def test_hold_rejects_unverified_or_stale_inputs(self):
        self.prepare_hold()
        for field, value in (("RAW_REPORT", "0" * 64), ("RAW", raw.VOICE), ("PATCH", raw.PATCH)):
            with self.subTest(field=field), patch.object(hold, field, value), self.assertRaises(ValueError):
                hold.run(self.android, self.result, True)
        for name in ("hold", "hold.json"):
            path = self.result / name
            path.touch()
            with self.assertRaisesRegex(ValueError, "Existing"):
                hold.run(self.android, self.result, True)
            path.unlink()
        self.compile.assert_not_called()
        s.verify(self.root, "raw")
        self.compile.side_effect = lambda *args: None
        with patch("builtins.print"), self.assertRaisesRegex(ValueError, "markers"):
            hold.run(self.android, self.result, True)
        self.assertFalse((self.result / "hold.json").exists())

    def test_optional_raw_build(self):
        self.prepare_raw()
        previous = (self.result / "voice.json").read_bytes()
        with patch("builtins.print"):
            raw.run(self.android, self.result, False)
            self.compile.assert_not_called()
            s.verify(self.root, "voice")
            self.assertFalse((self.result / "raw").exists())
            raw.run(self.android, self.result, True)
        self.compile.assert_called_once()
        s.verify(self.root, "raw")
        self.assertEqual((self.result / "voice.json").read_bytes(), previous)
        report = json.loads((self.result / "raw.json").read_text())
        self.assertEqual(report["voice"], json.loads(previous)["voice"])
        self.assertEqual(report["raw"]["policy"], s.RAW_POLICY)
        self.assertEqual(report["inputs"], {"side-key.patch": raw.PATCH_HASH})
        self.assertEqual(report["changed"], list(s.OUTPUTS))
        with self.assertRaises(ValueError):
            raw.run(self.android, self.result, True)

    def test_warm_restore_matches_sources_reports_live_outputs_and_ninja_history(self):
        self.prepare_raw()
        with patch("builtins.print"):
            raw.run(self.android, self.result, True)
        self.compile.reset_mock()
        report = self.result / "raw.json"
        pin = s.sha(report.read_bytes())
        log = self.android / "out/.ninja_log"
        log.write_text("# ninja log v5\n")
        raw.verify_warm(self.android, self.result, pin)
        with self.assertRaisesRegex(ValueError, "digest"):
            raw.verify_warm(self.android, self.result, "0" * 64)
        for path in (log, report, self.comparison, self.result / "voice.json",
                     self.result / "raw/services.jar.prof", self.live / "oat/arm64/services.vdex",
                     self.root / s.POLICY, self.root / s.ATM):
            with self.subTest(path=path):
                previous = path.read_bytes()
                path.write_bytes(b"" if path == log else b"{}")
                with self.assertRaises(ValueError):
                    raw.verify_warm(self.android, self.result, pin)
                path.write_bytes(previous)
        raw.verify_warm(self.android, self.result, pin)
        self.compile.assert_not_called()

    def test_raw_requires_verified_predecessor(self):
        self.prepare_raw()
        for path in (self.comparison, self.result / "watchdog.json", self.result / "voice.json",
                     self.live / "services.jar.prof", self.result / "voice/services.jar.prof",
                     self.result / "voice/oat/arm64/services.art", self.root / s.ATM, self.root / s.POLICY):
            with self.subTest(path=path):
                previous = path.read_bytes()
                path.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    raw.run(self.android, self.result, True)
                path.write_bytes(previous)
        with patch.object(raw, "PATCH", voice.PATCH), self.assertRaisesRegex(ValueError, "Unexpected"):
            raw.run(self.android, self.result, True)
        self.compile.assert_not_called()
        s.verify(self.root, "voice")
        self.compile.side_effect = lambda *args: None
        with patch("builtins.print"), self.assertRaisesRegex(ValueError, "markers"):
            raw.run(self.android, self.result, True)
        self.assertFalse((self.result / "raw.json").exists())

    def test_opt_in_voice_build(self):
        self.prepare_voice()
        previous = (self.result / "watchdog.json").read_bytes()
        with patch("builtins.print"):
            voice.run(self.android, self.result, False)
            self.compile.assert_not_called()
            s.verify(self.root, "watchdog")
            self.assertFalse((self.result / "voice").exists())
            voice.run(self.android, self.result, True)
        self.compile.assert_called_once()
        s.verify(self.root, "voice")
        self.assertEqual((self.result / "watchdog.json").read_bytes(), previous)
        report = json.loads((self.result / "voice.json").read_text())
        self.assertEqual(report["watchdog"], json.loads(previous)["watchdog"])
        self.assertEqual(report["voice"]["policy"], s.VOICE_POLICY)
        self.assertEqual(report["inputs"], {"side-voice.patch": voice.PATCH_HASH})
        self.assertEqual(report["changed"], list(s.OUTPUTS))
        with self.assertRaises(ValueError):
            voice.run(self.android, self.result, True)

    def test_voice_refuses_unverified_inputs(self):
        self.prepare_voice()
        for path in (self.comparison, self.result / "watchdog.json", self.live / "services.jar.prof",
                     self.result / "baseline/services.jar.prof", self.result / "button/services.jar.prof",
                     self.result / "watchdog/services.jar.prof", self.result / "watchdog/oat/arm64/services.vdex",
                     self.root / s.ATM, self.root / s.POLICY):
            with self.subTest(path=path):
                previous = path.read_bytes()
                path.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    voice.run(self.android, self.result, True)
                path.write_bytes(previous)
        with patch.object(voice, "PATCH", s.PATCH), self.assertRaisesRegex(ValueError, "voice patch"):
            voice.run(self.android, self.result, True)
        with patch.object(s, "feature_input", return_value=s.COLD_FEATURES), self.assertRaises(ValueError):
            voice.run(self.android, self.result, True)
        (self.result / "voice").symlink_to(self.result / "missing")
        with self.assertRaisesRegex(ValueError, "Existing"):
            voice.run(self.android, self.result, True)
        self.compile.assert_not_called()
        s.verify(self.root, "watchdog")

    def test_voice_rejects_stale_jar(self):
        self.prepare_voice()
        self.compile.side_effect = None
        with patch("builtins.print"), self.assertRaisesRegex(ValueError, "markers"):
            voice.run(self.android, self.result, True)
        self.assertFalse((self.result / "voice.json").exists())
