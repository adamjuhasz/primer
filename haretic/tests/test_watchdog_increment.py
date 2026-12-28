"""Isolated system_server fallback tests, offline only."""
import hashlib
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
                            *Path(tmp).glob("*.java")], check=True, timeout=30)
            for name in ("RebootGuardTest", "FallbackTest"):
                subprocess.run([java / "java", "-ea", "-cp", tmp, "com.android.server.wm." + name],
                               check=True, timeout=30)
