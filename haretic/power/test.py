#!/usr/bin/env python3
"""Verify and exercise the pinned SystemUI power menu patch offline."""
import argparse
import hashlib
from pathlib import Path
import os
import subprocess
import tempfile
from urllib.request import urlopen
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1] / ".local/framework"
REVISION = "deae936a3562542ec9cdba9b676e2d9b4d480539"
BASE = f"https://raw.githubusercontent.com/haretic/android_frameworks_base/{REVISION}"
DIALOG = "packages/SystemUI/src/com/android/systemui/globalactions/GlobalActionsDialogLite.java"
CONFIG = "packages/SystemUI/res/values/config.xml"
POLICY = "services/core/java/com/android/server/policy/PhoneWindowManager.java"
FILES = {
    "PhoneWindowManager.java": (POLICY, "7e473a951711d41b27c2f802153fc34c13ad323d367b6d5696bf68ec61be0a8b"),
    "GlobalActionsDialogLite.java": (DIALOG, "f6def3b833e2f8c4462ebba45aa27f0feea75a042bceacce212a7cee5b271d9a"),
    "SystemUI-config.xml": (CONFIG, "3c9fb4065ca902b32342ad1a775036f1466172bf781bacd8cf686e5f99887bbf"),
}


def stage(root, fetch):
    for name, (path, digest) in FILES.items():
        source = CACHE / name
        if CACHE.is_symlink() or source.is_symlink():
            raise SystemExit(f"Refusing symlink: {source}")
        missing = not source.exists()
        if missing:
            if not fetch:
                raise SystemExit(f"Missing {source}. Run with --fetch.")
            with urlopen(f"{BASE}/{path}", timeout=20) as response:
                data = response.read(512 * 1024 + 1)
        else:
            data = source.read_bytes()
        if len(data) > 512 * 1024 or hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"Source mismatch: {name}")
        if missing:
            CACHE.mkdir(parents=True, exist_ok=True)
            with source.open("xb") as stream:
                stream.write(data)
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def test(root):
    config = ET.parse(root / CONFIG)
    flags = config.findall("./bool[@name='config_restrictPowerMenuActions']")
    if len(flags) != 1 or flags[0].text != "false":
        raise SystemExit("Expected one opt-in boolean with default false")
    source = (root / DIALOG).read_text()

    def extract(start, end):
        offset = source.index(start)
        return source[offset:source.index(end, offset)]

    fragments = {
        "ACTIONS": extract("    private static boolean restrictPowerMenuActions(",
                           "        return actions;\n    }\n\n    /**") + "        return actions;\n    }",
        "RESTART": extract("    String[] getRestartActions()", "    @VisibleForTesting\n"),
        "SHUTDOWN": extract("        public boolean onLongPress()", "    @VisibleForTesting\n    abstract class EmergencyAction"),
        "SHADE": extract("        private void openShadeAndDismiss()", "        @NonNull"),
        "FOOTER": extract("            if (!restrictPowerMenuActions(dialog.getContext().getResources())",
                          "            final WindowRootViewBlurInteractor"),
        "STATS": extract("            if (!restrictPowerMenuActions(dialog.getContext().getResources()))",
                         "            container.setOnTouchListener"),
        "AFFORDANCE": extract("        boolean handledEmergencyAffordance", "        for (String actionKey : restartActions)"),
        "EMERGENCY": extract("                case EMERGENCY:", "                default:"),
    }
    harness = (HERE / "Regression.java.in").read_text()
    for key, code in fragments.items():
        harness = harness.replace("@" + key + "@", code)
    (root / "Regression.java").write_text(harness)
    java = Path(os.environ["JAVA_HOME"]) / "bin" if "JAVA_HOME" in os.environ else Path()
    policy = (root / POLICY).read_text()
    start = policy.index("    private static final long PRIMER_SHUTDOWN_MS")
    end = policy.index("    private void interceptPowerKeyUp(", start)
    harness = (HERE / "SideClick.java.in").read_text()
    hold = policy.index("        if (keyCode == KeyEvent.KEYCODE_POWER && !isInjected) {")
    hold_end = policy.index("        final boolean longPress =", hold)
    if hold >= policy.index("&& powerKeyHeldByFocusedWindow(event,"):
        raise SystemExit("Shutdown must observe power before focused window routing")
    harness = harness.replace("@HOLD@", policy[hold:hold_end])
    # Only stub the downstream Haretic actions. Exercise both early-return guards.
    for name, marker, boundary in (
        ("LONG_PRESS", "    private void powerLongPress(long eventTime) {", "        if (isWheelSideButtonInput())"),
        ("WHEEL_HINT", "    private final Runnable mWheelSideButtonHeldLong = () -> {", "        // Still the app"),
    ):
        offset = policy.index(marker) + len(marker)
        harness = harness.replace("@" + name + "@", policy[offset:policy.index(boundary, offset)])
    route = policy.index("                notifyPrimerSideClick(event, interactiveAndAwake")
    route_end = policy.index("                break;", route)
    harness = harness.replace("@METHOD@", policy[start:end])
    (root / "SideClick.java").write_text(harness.replace("@ROUTE@", policy[route:route_end]))
    subprocess.run([java / "javac", "SideClick.java"], cwd=root, check=True)
    subprocess.run([java / "java", "SideClick"], cwd=root, check=True)
    subprocess.run([java / "javac", "Regression.java"], cwd=root, check=True)
    subprocess.run([java / "java", "Regression"], cwd=root, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing fixtures only")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stage(root, args.fetch)
        for flags in (["--check"], []):
            subprocess.run(["git", "apply", "--whitespace=error", *flags,
                            HERE / "primer-power.patch"], cwd=root, check=True)
        test(root)
