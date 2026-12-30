"""Check offline, fault and on-device illustration builds from the repository root."""
import hashlib
import io
import json
import re
import subprocess
import sys
import wave
from pathlib import Path
from zipfile import BadZipFile, ZipFile, ZIP_STORED

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from haretic.inspect_apks import FALSE, OUTPUT, TOOLS, TRUE, check_filter, check_return_icon, dump, manifest, require


LINK = json.loads((Path(__file__).resolve().parents[1] / "contracts/primerlink-v3.json").read_text())


def check_manifest(apk, fault, connected, voice=False):
    root = manifest(apk)
    require(root.get("package") == "org.primer.book", "Unexpected package")
    if voice:
        mic = [p for p in root.findall("uses-permission")
               if p.attrib == {"android:name": "android.permission.RECORD_AUDIO"}]
        require(connected and not fault and len(mic) == 1, "Only voiceLab expects the microphone")
        root.remove(mic[0])
    if connected:
        permissions = root.findall("uses-permission")
        require(len(permissions) == 1 and
                permissions[0].attrib == {"android:name": "android.permission.INTERNET"},
                "Expected only INTERNET in connectedLab")
        root.remove(permissions[0])
    require(sorted(child.tag for child in root) == ["application", "queries", "uses-sdk"],
            "Unexpected permission or manifest declaration")
    app = root.find("application")
    expected = "ConnectedApplication" if connected else "StockFaultApplication" if fault else "StockApplication"
    if voice:
        expected = "VoiceApplication"
    require(app.get("android:name") == "org.primer.book." + expected, "Wrong application")
    require(app.get("android:testOnly") == TRUE, "Stock APK must be test-only")
    for name in ("debuggable", "allowBackup", "usesCleartextTraffic",
                 "defaultToDeviceProtectedStorage"):
        require(app.get("android:" + name, FALSE) == FALSE, f"Unsafe {name}")
    for name in ("permission", "process", "appComponentFactory", "sharedUserId"):
        require("android:" + name not in app.attrib and "android:" + name not in root.attrib,
                f"Unexpected {name}")
    if connected:
        # Check the actual merged APK, including class names after shrinking.
        names = {entry.get("android:name"): entry for entry in app}
        require(root.get("package") == LINK["package"] and
                all(LINK[k] in names for k in ("home", "reader", "return", "heartbeat")) and
                names[LINK["reader"]].get("android:process") == LINK["readerProcess"],
                "PrimerLink component drift")
        check_return_icon(app)
        provider = app.find("provider")
        require(provider is not None and not len(provider) and provider.attrib == {
            "android:name": "org.primer.book.SeedProvider",
            "android:authorities": "org.primer.book.setup",
            "android:process": ":reader",
            "android:permission": "android.permission.DUMP",
            "android:exported": TRUE,
        }, "Unexpected provisioning surface")
        app.remove(provider)
    require(sorted(child.tag for child in app) == ["activity", "activity", "receiver", "service"],
            "Unexpected stock component")
    components = {child.get("android:name"): child for child in app}
    require(set(components) == {"org.primer.book.HomeActivity", "org.primer.book.BookActivity",
                                "org.primer.book.HeartbeatService", "org.primer.policy.PrimerAdmin"},
            "Unexpected component name")
    home = components["org.primer.book.HomeActivity"]
    require(home.tag == "activity" and len(home) == 1 and
            home.get("android:launchMode") == "(type 0x10)0x2" and
            home.get("android:lockTaskMode") == "(type 0x10)0x3" and
            all(home.get("android:" + name) == TRUE for name in
                ("exported", "directBootAware", "excludeFromRecents")) and
            "android:process" not in home.attrib and "android:permission" not in home.attrib,
            "Incorrect HOME configuration")
    check_filter(home, [
        ("action", "android.intent.action.MAIN"),
        ("category", "android.intent.category.HOME"),
        ("category", "android.intent.category.DEFAULT"),
    ])
    reader = components["org.primer.book.BookActivity"]
    require(reader.tag == "activity" and not len(reader) and
            reader.get("android:exported") == FALSE and
            reader.get("android:process") == ":reader" and
            reader.get("android:launchMode") == "(type 0x10)0x0", "Incorrect reader isolation")
    service = components["org.primer.book.HeartbeatService"]
    require(service.tag == "service" and not len(service) and
            service.get("android:exported") == FALSE and "android:process" not in service.attrib,
            "Incorrect heartbeat service")
    admin = components["org.primer.policy.PrimerAdmin"]
    require(admin.tag == "receiver" and len(admin) == 2 and
            admin.get("android:exported") == TRUE and
            admin.get("android:permission") == "android.permission.BIND_DEVICE_ADMIN",
            "Incorrect device admin protection")
    check_filter(admin, [("action", "android.app.action.DEVICE_ADMIN_ENABLED")])
    meta = admin.find("meta-data")
    require(meta is not None and meta.get("android:name") == "android.app.device_admin",
            "Missing admin metadata")
    resource = meta.get("android:resource", "").removeprefix("@")
    require(f"spec resource {resource} org.primer.book:xml/primer_admin:" in dump(apk, "resources"),
            "Incorrect admin policy resource")


def inspect(apk, fault=False, connected=False, voice=False):
    check_manifest(apk, fault, connected, voice)
    signature = subprocess.check_output([TOOLS / "apksigner", "verify", "--print-certs", apk],
                                        text=True)
    require(re.findall(r"^Signer #\d+ certificate DN: (.*)$", signature, re.M)
            == ["C=US, O=Android, CN=Android Debug"], "Expected one debug signer")
    cert = re.findall(r"^Signer #1 certificate SHA-256 digest: ([0-9a-f]{64})$", signature, re.M)
    require(len(cert) == 1, "Missing signer digest")
    markers = (b"StockFaultApplication", b"org.primer.book.TEST_CRASH",
               b"org.primer.book.TEST_STALL", b"Primer controlled reader crash")
    with ZipFile(apk) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)), "Duplicate APK entries")
        require("classes.dex" in names, "Missing reader code")
        font = Path("android/app/src/main/res/font/primer_story.ttf").read_bytes()
        require(any(archive.read(name) == font for name in names if name.endswith(".ttf")),
                "Expected the intact Primer Story font")
        # SoundPool opens the raw resource by file descriptor. AAPT can rename it.
        sounds = [name for name in names if name.endswith(".wav")]
        expected = {"firefly.wav": (44100, 396900), "wait_soft.wav": (24000, 18000)} if connected else {}
        require(len(sounds) == len(expected), "Unexpected number of reader sounds")
        for filename, (rate, frames) in expected.items():
            sample = (Path("android/app/src/connectedLab/res/raw") / filename).read_bytes()
            require(any(archive.getinfo(name).compress_type == ZIP_STORED and archive.read(name) == sample
                        for name in sounds), f"{filename} must be stored intact")
            with wave.open(io.BytesIO(sample)) as wav:
                require((wav.getnchannels(), wav.getsampwidth(), wav.getframerate(),
                         wav.getnframes()) == (1, 2, rate, frames) and
                        len(wav.readframes(frames)) == 2 * frames, f"Unexpected mono PCM16 in {filename}")
        native = {"lib/arm64-v8a/libvosk.so", "lib/arm64-v8a/libjnidispatch.so"} if voice else set()
        require({name for name in names if name.startswith("lib/")} == native, "Unexpected native libraries")
        assets = {"assets/TEST.der", "assets/demo.primer"}
        if voice:
            model = "assets/vosk-model-small-en-us-0.15.zip"
            assets.add(model)
            require(hashlib.sha256(archive.read(model)).hexdigest() ==
                    "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498",
                    "Unexpected speech model")
            dex = archive.read("classes.dex")
            require(all(value.encode() in dex for value in
                        [LINK["action"], LINK["permission"], LINK["launcher"], *LINK["legacy"], *LINK["layouts"],
                         *LINK["extras"], *LINK["phases"]]), "PrimerLink relay drift")
            require(all(marker in dex for marker in (b"getSentFromUid", b".SIDE_VOICE", b".SIDE_KEY_V2", b".SIDE_KEY_V3",
                    b".SIDE_KEY_V4", b"policy", b"previousDown", b"continueUntil", b"confirm",
                    b"untrusted_story_idea", b"Lorg/vosk/Recognizer;", b"Landroid/media/AudioRecord;")),
                    "Incomplete voice reader")
        require({name for name in names if name.startswith("assets/")} == assets, "Unexpected assets")
        require(archive.read("assets/TEST.der") == Path("contracts/TEST.der").read_bytes() and
                archive.read("assets/demo.primer") == Path("fixtures/packs/demo.primer").read_bytes(),
                "Stock fixture mismatch")
        for name in names:
            data = archive.read(name)
            require(not re.search(rb'sk-or-v1-[a-fA-F0-9]{64}', data), "Embedded key in APK")
            require(b"AdultActivity" not in data and b"org.primer.book.ILLUSTRATE" not in data,
                    "Unexpected editor")
            if not connected:
                require(b"org.primer.book.setup" not in data and b"openrouter.ai" not in data
                        and b"elevenlabs/eleven-v4-turbo" not in data,
                        "Connected code in offline build")
            if not fault:
                require(not any(marker in data for marker in markers), f"Fault injection in {name}")
            require(b"OPENROUTER" not in data and b"test-crash-once" not in data,
                    f"Unexpected debug payload in {name}")
        if fault:
            dex = archive.read("classes.dex")
            require(all(marker in dex for marker in (*markers, b"android.permission.DUMP")),
                    "Missing stock fault injection markers")
        if connected:
            dex = archive.read("classes.dex")
            require(all(marker in dex for marker in
                        (b"org.primer.book.setup", b"AndroidKeyStore", b"AES/GCM/NoPadding")),
                    "Missing connected features")
            require(not any(marker in dex for marker in
                            (b"objects: array of up to", b"tight bounding box", b"Candidate to evaluate and locate")),
                    "Deferred annotation prompt in connected reader")
            require(not any(marker in dex for marker in
                        (b"Review the LAST picture", b"/endpoints", b"pricing-image",
                         b"offline fixture received", b"offline-rejected-fixture")),
                    "Unexpected review, pricing lookup or test transport")
            # Each short ASCII DEX string has a one-byte length and a NUL terminator.
            for literal in (b"https://openrouter.ai/api/v1", b"black-forest-labs/flux-3-image-klein",
                            b"deepseek/deepseek-v4.1-flash-1214", b"meta/muse-ember-1.1", b"meta/muse-image-2",
                            b"elevenlabs/eleven-v4-turbo",
                            b"/audio/speech", b"sarah", b"george", b"lily"):
                require(bytes([len(literal)]) + literal + b"\0" in dex,
                        f"Missing connected literal {literal.decode()}")
    return cert[0]


if __name__ == "__main__":
    try:
        lab = OUTPUT / "stockLab/app-stockLab.apk"
        fault = OUTPUT / "stockFault/app-stockFault.apk"
        connected = OUTPUT / "connectedLab/app-connectedLab.apk"
        if sys.argv[1:] == ["--voice"]:
            voice = OUTPUT / "voiceLab/app-voiceLab.apk"
            require(inspect(voice, connected=True, voice=True) == inspect(connected, connected=True),
                    "Reader signer mismatch")
            print(f"PASS_HOST {voice} sha256={hashlib.sha256(voice.read_bytes()).hexdigest()}")
            sys.exit(0)
        require(not sys.argv[1:], "Unknown inspection option")
        require(inspect(lab) == inspect(fault, fault=True) == inspect(connected, connected=True),
                "Stock signing certificates differ")
        for apk in (lab, fault, connected):
            print(f"PASS_HOST {apk} sha256={hashlib.sha256(apk.read_bytes()).hexdigest()}")
    except (OSError, ValueError, subprocess.CalledProcessError, BadZipFile) as error:
        sys.exit(f"Stock APK inspection failed: {error}")
