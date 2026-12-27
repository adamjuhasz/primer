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
    "ActivityStartInterceptor": "6375ed5c6c37cfb9dfaaf72683708f5bb405c9ca70c33420731f60cffb639b63",
    "ActivityStarter": "a42a261079b21c8a6012c76371b85fb95c141875d372fe307e1e77cd1dbd4af7",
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
    interceptor = read("ActivityStartInterceptor")
    starter = read("ActivityStarter")
    snippets = {
        "CONTROLLER": extract(controller, "    boolean isActivityAllowed(",
                              "    private boolean isWirelessEmergencyAlert("),
        "RESET": extract(interceptor, "        mResolvedType = resolvedType;",
                         "        mInTaskFragment = inTaskFragment;"),
        "INTERCEPT": extract(interceptor, "    private boolean interceptLockTaskModeViolation",
                             "    private boolean interceptDistractingPackage"),
        "START": extract(starter, "        if (mInterceptor.intercept(",
                         "        // If permissions need a review"),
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
        patch = HERE / "primer.patch"
        for flags in (["--check"], []):
            subprocess.run(["git", "apply", *flags, patch], cwd=root, check=True)
        test(root)
