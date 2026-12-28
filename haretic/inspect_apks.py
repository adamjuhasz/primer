"""Fail closed on unexpected Haretic APK surfaces. Run from the repository root."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

TOOLS = Path(os.environ["ANDROID_HOME"]) / "build-tools/35.0.0"
OUTPUT = Path("android/app/build/outputs/apk")
TRUE = "(type 0x12)0xffffffff"
FALSE = "(type 0x12)0x0"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def dump(apk, *args):
    return subprocess.check_output([TOOLS / "aapt", "dump", *args, apk], text=True)


def manifest(apk):
    # Preserve parentage: the HOME package query cannot substitute for an activity filter.
    root = ET.Element("root")
    stack = [(-1, root)]
    for line in subprocess.check_output(
        [TOOLS / "aapt", "dump", "xmltree", apk, "AndroidManifest.xml"], text=True
    ).splitlines():
        indent = len(line) - len(line.lstrip())
        entry = line.strip()
        if entry.startswith("N: "):
            continue
        while stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if entry.startswith("E: "):
            stack.append((indent, ET.SubElement(parent, entry.split()[1])))
        else:
            match = re.fullmatch(r'A: ([^=(]+)(?:\(0x[0-9a-f]+\))?=(.*)', entry)
            require(match, f"Unrecognized manifest entry {entry}")
            name, value = match.groups()
            require(name not in parent.attrib, f"Duplicate attribute {name}")
            parent.set(name, value.split(" (Raw: ", 1)[0].strip('"'))
    require(len(root) == 1 and root[0].tag == "manifest", "Invalid manifest root")
    return root[0]


def check_filter(component, expected):
    filters = component.findall("intent-filter")
    require(len(filters) == 1, "Expected one intent filter")
    actual = sorted((item.tag, item.get("android:name")) for item in filters[0])
    require(actual == sorted(expected), f"Unexpected intent filter {actual}")


def check_return_icon(app):
    entry, = [item for item in app.findall("activity")
              if item.get("android:name") == "org.primer.book.ReturnToPrimerActivity"]
    require(len(entry) == 1 and entry.attrib == {
        "android:name": "org.primer.book.ReturnToPrimerActivity", "android:exported": TRUE,
        "android:taskAffinity": "", "android:excludeFromRecents": TRUE, "android:noHistory": TRUE,
    }, "Unexpected launcher entry")
    check_filter(entry, [("action", "android.intent.action.MAIN"),
                         ("category", "android.intent.category.LAUNCHER")])
    app.remove(entry)


def check_icon(apk, app):
    resources = dump(apk, "--values", "resources")

    def drawable(name):
        pattern = (r'\n +resource (0x[0-9a-f]+) org\.primer\.book:drawable/' + name
                   + r': [^\n]+\n +\(string8\) "(res/[^"]+)"')
        match, = re.findall(pattern, resources)
        return match

    icon, xml = drawable("icon")
    art, png = drawable("primer_icon")
    _, cover = drawable("primer_cover")
    require(app.get("android:icon") == app.get("android:roundIcon") == "@" + icon,
            "Expected one adaptive icon for both launcher shapes")
    tree = subprocess.check_output([TOOLS / "aapt", "dump", "xmltree", apk, xml], text=True)
    require("E: adaptive-icon " in tree and
            re.search(r"android:src\([^)]+\)=@" + art + r"$", tree, re.M),
            "Adaptive icon must reference the Primer artwork")
    subprocess.run(["java", "-Djava.awt.headless=true", "haretic/branding/CheckIcon.java",
                    apk, png, cover], check=True)


def check_manifest(apk, lab):
    root = manifest(apk)
    require(root.get("package") == "org.primer.book", "Unexpected package")
    require(sorted(item.tag for item in root) == ["application", "queries", "uses-sdk"],
            "Unexpected permission, feature or manifest declaration")
    app = root.find("application")
    require(sorted(item.tag for item in app) == ["activity", "receiver"],
            "Unexpected application component")
    for name in ("debuggable", "allowBackup", "usesCleartextTraffic",
                 "defaultToDeviceProtectedStorage"):
        require(app.get("android:" + name, FALSE) == FALSE, f"Unsafe {name}")
    require(app.get("android:testOnly") == (TRUE if lab else FALSE), "Incorrect testOnly flag")
    require("android:name" not in app.attrib and "android:permission" not in app.attrib,
            "Unexpected application override")

    check_icon(apk, app)
    check_home_admin(apk, app)


def check_home_admin(apk, app):
    home = app.find("activity")
    require(home.get("android:name") == "org.primer.book.BookActivity"
            and home.get("android:launchMode") == "(type 0x10)0x2"
            and home.get("android:lockTaskMode") == "(type 0x10)0x3"
            and all(home.get("android:" + name) == TRUE for name in
                    ("exported", "directBootAware", "excludeFromRecents"))
            and "android:permission" not in home.attrib
            and len(home) == 1, "Incorrect HOME configuration")
    check_filter(home, [
        ("action", "android.intent.action.MAIN"),
        ("category", "android.intent.category.HOME"),
        ("category", "android.intent.category.DEFAULT"),
    ])

    admin = app.find("receiver")
    require(admin.get("android:name") == "org.primer.policy.PrimerAdmin"
            and admin.get("android:exported") == TRUE
            and admin.get("android:permission") == "android.permission.BIND_DEVICE_ADMIN"
            and len(admin) == 2, "Incorrect device admin protection")
    check_filter(admin, [("action", "android.app.action.DEVICE_ADMIN_ENABLED")])
    meta = admin.find("meta-data")
    require(meta is not None and meta.get("android:name") == "android.app.device_admin",
            "Missing admin metadata")
    resource = meta.get("android:resource", "").removeprefix("@")
    require(f"spec resource {resource} org.primer.book:xml/primer_admin:" in dump(apk, "resources"),
            "Incorrect admin policy resource")


def inspect(apk, lab):
    check_manifest(apk, lab)
    signature = subprocess.run([TOOLS / "apksigner", "verify", "--print-certs", apk],
                               capture_output=True, text=True)
    if lab:
        require(signature.returncode == 0 and
                "Signer #1 certificate DN: C=US, O=Android, CN=Android Debug" in signature.stdout,
                "Expected verified debug-signed lab APK")
    else:
        require(signature.returncode != 0 and "Missing META-INF/MANIFEST.MF" in signature.stderr,
                "Expected unsigned appliance APK")

    key = Path("contracts/TEST.der").read_bytes()
    with ZipFile(apk) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)), "Duplicate APK entries")
        assets = {name for name in names if name.startswith("assets/")}
        require(assets == ({"assets/TEST.der", "assets/demo.primer"} if lab else set()),
                f"Unexpected assets {assets}")
        if lab:
            pack = Path("fixtures/packs/demo.primer")
            require(archive.read("assets/TEST.der") == key and
                    archive.read("assets/demo.primer") == pack.read_bytes(),
                    "Lab fixture mismatch")
            subprocess.run(["node", "tooling/fixtures/src/verify.ts", pack], check=True)
        forbidden = [b"FaultApplication", b"test-crash-once", b"incoming.primer",
                     b"simulate-missing-key", b"restart-test-book", b"rollback-test-book",
                     b"OPENROUTER"]
        if not lab:
            forbidden.extend([key, b"test-v1", b"TEST.der", b"demo.primer"])
        require("classes.dex" in names, "Missing reader code")
        for name in names:
            require(not name.startswith("lib/"), f"Unexpected native library {name}")
            data = archive.read(name)
            require(not any(marker in data for marker in forbidden), f"Debug or test payload in {name}")
    print(f"PASS_HOST {apk} sha256={hashlib.sha256(apk.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    try:
        inspect(OUTPUT / "appliance/app-appliance-unsigned.apk", False)
        inspect(OUTPUT / "lab/app-lab.apk", True)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"APK inspection failed: {error}")
