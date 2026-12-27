#!/usr/bin/env python3
"""Stage the pinned files in an isolated directory and run Java host tests."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
REVISION = "deae936a3562542ec9cdba9b676e2d9b4d480539"
WM = Path("services/core/java/com/android/server/wm")
HASHES = {
    "InsetsPolicy": "9ac737cf40df869584b18507044e8b297bf69cda4779344f1db7541533e93de6",
    "DisplayPolicy": "2ce87c73590e121a0dcbc2aa018b2554ec94acf0770da642940dc51288466086",
    "ActivityTaskManagerService": "4c0e1bbc9c6deaac4b7eeb5d5d9e84b264a833da006fdb6e7760ba35ad9d8347",
    "LockTaskController": "929fb43d3bba2487a1ab9498be18b3fcea86bed8a1808d4034188dbce379d903",
}


def stage(root, source):
    (root / WM).mkdir(parents=True)
    for name, expected in HASHES.items():
        path = WM / (name + ".java")
        if source:
            data = (source / path.name).read_bytes()
        else:
            url = f"https://raw.githubusercontent.com/haretic/android_frameworks_base/{REVISION}/{path}"
            with urlopen(url, timeout=20) as response:
                data = response.read(512 * 1024)
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"Source mismatch: {path}")
        (root / path).write_bytes(data)


def extract(source, start, end):
    offset = source.index(start)
    return source[offset:source.index(end, offset)]


def test(root):
    def read(name):
        return (root / WM / (name + ".java")).read_text()

    controller = read("LockTaskController")
    policy = read("DisplayPolicy")
    atm = read("ActivityTaskManagerService")
    if ('if (mPolicy.suppressPrimerBarSwipe(mFocusedWin, types))' not in read("InsetsPolicy")
            or 'if (suppressPrimerBarSwipe(mFocusedWindow, SHOW_TYPES_FOR_SWIPE))' not in policy
            or 'SHOW_TYPES_FOR_PANIC = Type.navigationBars();' not in policy):
        raise SystemExit("Bar gesture coverage missing")
    snippets = {
        "POLICY": extract(policy, "    void updateImmersiveConfirmation()",
                          "    private boolean isImmersiveMode(WindowState win)"),
        "UPDATE": extract(policy, "        final boolean isImmersiveMode = isImmersiveMode(win);",
                          "        // Show transient bars for panic"),
        "OWNER": extract(atm, "    boolean isDeviceOwner(int uid)",
                         "    boolean isAffiliatedProfileOwner("),
        "REFRESH": extract(controller, "    void refreshImmersiveConfirmation()",
                           "    // This method should only be called on the handler thread"),
        "START": extract(controller, "            mLockTaskModeState = lockTaskModeState;",
                         "            setStatusBarState(lockTaskModeState, userId);"),
        "STOP": extract(controller, "        mLockTaskModeState = LOCK_TASK_MODE_NONE;",
                        "        // When lock task ends"),
    }
    harness = (HERE / "Regression.java.in").read_text()
    for key, code in snippets.items():
        harness = harness.replace("@" + key + "@", code)
    (root / "Regression.java").write_text(harness)
    java = Path(os.environ["JAVA_HOME"]) / "bin" if "JAVA_HOME" in os.environ else Path()
    subprocess.run([java / "javac", "Regression.java"], cwd=root, check=True)
    subprocess.run([java / "java", "Regression"], cwd=root, check=True)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        raise SystemExit("Usage: test.py [flat-source-directory]")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stage(root, Path(sys.argv[1]) if len(sys.argv) == 2 else None)
        patch = HERE / "primer-immersive.patch"
        for flags in (["--check"], []):
            subprocess.run(["git", "apply", *flags, patch], cwd=root, check=True)
        test(root)
