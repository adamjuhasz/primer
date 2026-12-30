"""Isolated system_server fallback tests, offline only."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
BASE = HERE / "watchdog"
STAGE = HERE / "increments/watchdog"
WM = Path("services/core/java/com/android/server/wm")


class WatchdogIncrementTest(unittest.TestCase):
    def test_paired_watchdogs(self):
        contract = json.loads((HERE.parent / "contracts/primerlink-v2.json").read_text())
        system = (STAGE / "PrimerWatchdog.java").read_text()
        reader = (HERE.parent / "android/app/src/stockLab/java/org/primer/book/HeartbeatService.kt").read_text()
        package = contract["package"]
        self.assertIn(f'BOOK = "{package}"', system)
        for key in ("home", "reader"):
            self.assertTrue(contract[key].startswith(package + "."))
            self.assertIn(f'{key.upper()} = BOOK + "{contract[key][len(package):]}"', system)
        ms = contract["watchdogMs"]
        for key, field in (("systemInterval", "INTERVAL"), ("stable", "STABLE")):
            self.assertIn(f'{field} = {ms[key]:_}L;', system)
        for key in ("period", "timeout", "grace"):
            self.assertIn(f'const val {key.upper()} = {ms[key]:_}L', reader)
        self.assertLess(ms["period"], ms["timeout"])
        self.assertLess(ms["timeout"] + ms["grace"], ms["systemInterval"])

    def test_atm_hook(self):
        source = HERE.parent / ".local/framework/ActivityTaskManagerService.java"
        if not source.exists():
            self.skipTest("Pinned ActivityTaskManagerService unavailable offline")
        original = source.read_bytes()
        self.assertEqual(hashlib.sha256(original).hexdigest(),
                         "4c0e1bbc9c6deaac4b7eeb5d5d9e84b264a833da006fdb6e7760ba35ad9d8347")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / WM / source.name
            target.parent.mkdir(parents=True)
            target.write_bytes(original)
            subprocess.run(["git", "apply", "--whitespace=error", BASE / "heartbeat.patch"],
                           cwd=tmp, check=True)
            self.assertEqual(target.read_text().count("mPrimerWatchdog::refresh"), 4)

    def test_fallback(self):
        fakes = BASE / "tests"
        home = os.environ.get("PRIMER_JDK") or os.environ.get("JAVA_HOME")
        brew = Path("/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home/bin")
        java = Path(home) / "bin" if home else brew if brew.is_dir() else Path()
        with tempfile.TemporaryDirectory() as tmp:
            # Extend the original single-activity doubles only in this temporary tree.
            service = (fakes / "ActivityTaskManagerService.java").read_text()
            service = service.replace("Object root;", "Task root;").replace(
                "Object getRootTask()", "Task getRootTask()").replace(
                "final Object task = new Object();",
                "Task task = new Task(); Component mActivityComponent = new Component();").replace(
                "Object getTask()", "Task getTask()").replace(
                "void killApplicationSync", """
                boolean unlocked = true;
                boolean isUserRunning(int user, int flags) {
                    assert !Thread.holdsLock(mGlobalLock);
                    return unlocked && user == 0 && flags == ActivityManager.FLAG_AND_UNLOCKED;
                }
                void killApplicationSync""")
            (Path(tmp) / "ActivityTaskManagerService.java").write_text(service)
            am = (fakes / "android/app/ActivityManager.java").read_text()
            (Path(tmp) / "ActivityManager.java").write_text(am.replace(
                "class ActivityManager {", "class ActivityManager { public static final int FLAG_AND_UNLOCKED = 8;"))
            sources = [p for p in (fakes / "android").rglob("*.java") if p.name != "ActivityManager.java"]
            subprocess.run([java / "javac", "--release", "17", "-d", tmp, *sources,
                            fakes / "IoThread.java", BASE / "RebootGuard.java",
                            BASE / "RebootGuardTest.java", STAGE / "PrimerWatchdog.java",
                            STAGE / "tests/FallbackTest.java",
                            HERE / "tests/WatchdogTransitionTest.java",
                            *Path(tmp).glob("*.java")], check=True, timeout=30)
            for name in ("RebootGuardTest", "FallbackTest", "WatchdogTransitionTest"):
                subprocess.run([java / "java", "-ea", "-cp", tmp, "com.android.server.wm." + name],
                               check=True, timeout=30)
