"""Two source builds in a disposable, verified cold restore. Never assembles images."""
import argparse
import hashlib
import json
import os
import pwd
from pathlib import Path
import shutil
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
PATCH = HERE.parent / "button/side-click.patch"
VOICE_POLICY = "d05b12ba412621804062b2ed55d577123a77e8906916c7ae94d161a540f8c33f"
RAW_POLICY = "3334808ed68b386eb4c1e18ab75fd44e93bcc9473a76b2639440ba9670a55051"
HOLD_POLICY = "04769f9af5628884911c9933dbeb5198af2fec9f22fc1ca65e8ec0024e236e7c"
GESTURES_POLICY = "99f5d945590cb4a88e973e6f68047808b34c363f11699820fe2a37a0b2badabb"
REV = "deae936a3562542ec9cdba9b676e2d9b4d480539"
DEVICE_REV = "7e62f5006a6c8f28a2ea5fb96ea5b70722fc7506"
FEATURES = "permissions/r1-hardware.xml"
COLD_FEATURES = "c21feb1c7a46723a663fe49c87c7a4c8d269ef558ba8bf4dffa49b39cb618a3b"
UPSTREAM_FEATURES = "bc5d1212c2bbecfa4062404a7340e9a637f3ac86ad13c6b59388a439394f4788"
POLICY = "services/core/java/com/android/server/policy/PhoneWindowManager.java"
WM = Path(POLICY).parents[1] / "wm"
ATM = str(WM / "ActivityTaskManagerService.java")
HEARTBEAT = HERE.parents[1] / "watchdog/heartbeat.patch"
WATCHDOG_FILES = {
    str(WM / "PrimerWatchdog.java"): HERE.parent / "watchdog/PrimerWatchdog.java",
    str(WM / "RebootGuard.java"): HERE.parents[1] / "watchdog/RebootGuard.java",
}
WATCHDOG_HASHES = {
    ATM: "a7c90c678cd8f22992c8f5fcf3d2937c9343e2556fc4ee028a3a440cbd0dac7b",
    str(WM / "PrimerWatchdog.java"): "45f9bc7f19f50a30cb54dd2b222fd4135549a208798916eb3eec1cd4878acc43",
    str(WM / "RebootGuard.java"): "c17a939168b16e4cf803d2f7e6f9060440aa3e76f50972ccfa172af29e7b4038",
}
OUTPUTS = ("services.jar", "services.jar.prof", "oat/arm64/services.art",
           "oat/arm64/services.odex", "oat/arm64/services.vdex")
COLD = {p: h for h, p in (x.split() for x in (HERE / "cold.sha256").read_text().splitlines())}


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root)


def feature_input(android, *, restore=False):
    """R8 uses product feature declarations to remove unreachable services."""
    root = android / "device/rabbit/r1"
    path = root / FEATURES
    require(path.resolve() == path and path.is_file(), "Missing hardware declarations")
    require(git(root, "rev-parse", "HEAD").decode().strip() == DEVICE_REV and
            not git(root, "diff", "--cached", "--name-only", "--", FEATURES), "Wrong device tree")
    require(sha(git(root, "show", "HEAD:" + FEATURES)) == UPSTREAM_FEATURES, "Wrong feature source")
    current = sha(path.read_bytes())
    require(current in (COLD_FEATURES, UPSTREAM_FEATURES), "Unrecognized hardware declarations")
    if restore and current == COLD_FEATURES:
        git(root, "restore", "--source=HEAD", "--worktree", "--", FEATURES)
        require(sha(path.read_bytes()) == UPSTREAM_FEATURES, "Failed to restore hardware declarations")
    return sha(path.read_bytes())


def check_dependency(face):
    expected = {p: h for h, p in (x.split() for x in (HERE / "face.blobs").read_text().splitlines())}
    require(len(expected) == 8 and face.resolve() == face and face.is_dir(), "Missing FaceUnlock")
    found = {}
    for path in face.rglob("*"):
        require(not path.is_symlink(), "Unexpected FaceUnlock symlink")
        if path.is_file():
            data = path.read_bytes()
            found[str(path.relative_to(face))] = hashlib.sha1(
                f"blob {len(data)}\0".encode() + data).hexdigest()
    require(found == expected, "Need exactly the pinned FaceUnlock framework subtree")


def verify(root, state):
    require(root.resolve() == root and git(root, "rev-parse", "HEAD").decode().strip() == REV,
            "Unexpected frameworks/base checkout")
    require(not git(root, "diff", "--cached", "--name-only"), "Staged framework changes")
    diff = git(root, "diff", "--no-renames", "--name-only", "-z")
    extra = git(root, "ls-files", "--others", "-z")
    changed = set((diff + extra).decode().split("\0")) - {""}
    expected = {"cold": set(COLD), "baseline": set(), "button": {POLICY},
                "watchdog": {POLICY, *WATCHDOG_HASHES}, "voice": {POLICY, *WATCHDOG_HASHES},
                "raw": {POLICY, *WATCHDOG_HASHES}, "hold": {POLICY, *WATCHDOG_HASHES},
                "gestures": {POLICY, *WATCHDOG_HASHES}}[state]
    require(changed == expected, f"{state} mismatched paths {sorted(changed ^ expected)}")
    if state == "cold":
        for name, digest in COLD.items():
            path = root / name
            require(path.resolve() == path and (sha(path.read_bytes()) if path.exists() else "-")
                    == digest, f"Unexpected cold input {name}")
    policy = root / POLICY
    require(policy.resolve() == policy, "Unexpected policy path")
    pristine = git(root, "show", "HEAD:" + POLICY)
    require(sha(pristine) == "7e473a951711d41b27c2f802153fc34c13ad323d367b6d5696bf68ec61be0a8b",
            "Unexpected pristine policy")
    require(sha(PATCH.read_bytes()) == "bd43d6eb1c65613438794292d9312a23393c2e3953df9341066393c10fae2ca6",
            "Unexpected button patch")
    if state == "gestures":
        require(sha(policy.read_bytes()) == GESTURES_POLICY, "Unexpected gestures policy changes")
    elif state == "hold":
        require(sha(policy.read_bytes()) == HOLD_POLICY, "Unexpected hold policy changes")
    elif state == "raw":
        require(sha(policy.read_bytes()) == RAW_POLICY, "Unexpected raw policy changes")
    elif state == "voice":
        require(sha(policy.read_bytes()) == VOICE_POLICY, "Unexpected voice changes")
    elif state in ("button", "watchdog"):
        require(sha(policy.read_bytes()) == "b091071f3e9fe9a83b14eaed134be0cdc632dde90bfa81b59e8f598c122a91ea",
                "Unexpected button changes")
    else:
        require(policy.read_bytes() == pristine, "Unexpected policy")
        git(root, "apply", "--check", "--whitespace=error", PATCH)
    if state in ("watchdog", "voice", "raw", "hold", "gestures"):
        for name, digest in WATCHDOG_HASHES.items():
            path = root / name
            require(path.resolve() == path and path.is_file() and sha(path.read_bytes()) == digest,
                    f"Unexpected watchdog change {name}")


def restore(root):
    verify(root, "cold")
    extras = git(root, "ls-files", "--others").decode().splitlines()
    require(set(extras) == {str(Path(POLICY).parents[1] / "wm" / f)
                            for f in ("PrimerWatchdog.java", "RebootGuard.java")}, "Unknown additions")
    git(root, "restore", "--source=HEAD", "--worktree", "--", *sorted(set(COLD) - set(extras)))
    for name in extras:
        (root / name).unlink()
    verify(root, "baseline")


def dex_hashes(jar, button, *, watchdog=False, voice=False, raw=False, hold=False, gestures=False):
    markers = [b"PhoneWindowManager;", b"org.primer.book", b"SIDE_CLICK",
               b"PrimerWatchdog", b"RebootGuard", b"ro.primer."]
    expected = set(markers[:3 if button else 1])
    if watchdog:
        require(button, "Watchdog requires button")
        markers.extend([b"Lcom/android/server/wm/PrimerWatchdog;", b"Lcom/android/server/wm/RebootGuard;",
                        b"mPrimerWatchdog", b"PrimerRecovery", b"primer-recovery-attempted"])
        expected.update(set(markers) - {b"ro.primer."})
    if voice:
        require(watchdog, "Voice requires watchdog")
        markers.extend([b"org.primer.book.SIDE_VOICE", b"mtk-pmic-keys", b"mt6779-keypad",
                        b"setShareIdentityEnabled"])
        expected.update(markers[-4:])
    if raw or hold or gestures:
        require(sum((raw, hold, gestures)) == 1, "Ambiguous button protocol")
        require(watchdog and not voice, "Raw button requires watchdog without voice relay")
        expected.remove(b"SIDE_CLICK")
        markers.append(b"SIDE_VOICE")
        # Earlier and later relays must never coexist in one system service.
        actions = [b"org.primer.book.SIDE_KEY_V2", b"org.primer.book.SIDE_KEY_V3",
                   b"org.primer.book.SIDE_KEY_V4"]
        markers.extend(actions)
        action = actions[0 if raw else 1 if hold else 2]
        linked = [action, b"mtk-pmic-keys", b"mt6779-keypad",
                  b"setShareIdentityEnabled", b"getScanCodeState", b"previousDown",
                  b"continueUntil", b"confirm"]
        if hold:
            # Match complete short ASCII DEX strings. The default name is also
            # a suffix of the alternate layout, so substring checks are insufficient.
            linked.extend(bytes([len(v)]) + v + b"\0" for v in (
                b"primer_side_button_layout", b"layout", b"hold_to_talk", b"click_hold_to_talk",
                b"claimForSystem", b"cancelDelivery", b"mPrimerSideButtonLayout="))
        if gestures:
            linked.extend(bytes([len(v)]) + v + b"\0" for v in (
                b"primer_side_button_policy", b"policy", b"claimForSystem", b"cancelDelivery",
                b"mPrimerSideButtonPolicy=", b"ordinal", b"wire"))
            linked.append(b"Lcom/android/server/policy/PhoneWindowManager$PrimerGesturePolicy;")
        markers.extend(linked)
        expected.update(linked)
    found = set()
    hashes = {}
    with zipfile.ZipFile(jar) as archive:
        for entry in archive.infolist():
            if entry.filename.endswith(".dex"):
                require(entry.file_size < 64 << 20 and entry.filename not in hashes, "Unexpected DEX")
                data = archive.read(entry)
                require(data.startswith(b"dex\n"), "Missing DEX header")
                hashes[entry.filename] = sha(data)
                found.update(m for m in markers if m in data)
    require(found == expected, f"Unexpected services markers {found}")
    return hashes


def inspect_outputs(folder, state, policy):
    hashes = {}
    for relative in OUTPUTS:
        path = folder / relative
        require(path.resolve() == path and path.is_file() and path.stat().st_size > 0,
                f"Missing or unsafe output {path}")
        hashes[relative] = sha(path.read_bytes())
    linked = state in ("watchdog", "voice", "raw", "hold", "gestures")
    dex = dex_hashes(folder / OUTPUTS[0], linked or state == "button", watchdog=linked,
                     voice=state == "voice", raw=state == "raw", hold=state == "hold",
                     gestures=state == "gestures")
    return {"files": hashes, "dex": dex, "policy": policy}


def compile_services(android, using):
    require(feature_input(android) == UPSTREAM_FEATURES, "Refusing stripped hardware features")
    subprocess.run(["bash", HERE / "compile.sh", *using], cwd=android, check=True)
    require(feature_input(android) == UPSTREAM_FEATURES, "Hardware feature set changed")


def build(android, result, state):
    root = android / "frameworks/base"
    face = android / "packages/apps/FaceUnlock"
    check_dependency(face)
    verify(root, state)
    folder = result / state
    folder.mkdir()
    using = ["out/target/product/r1/system/framework/" + path for path in OUTPUTS]
    compile_services(android, using)
    verify(root, state)
    check_dependency(face)
    for relative, source in zip(OUTPUTS, using):
        path = android / source
        require(path.resolve() == path and path.is_file() and path.stat().st_size > 0,
                f"Missing or unsafe {source}")
        dest = folder / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    return inspect_outputs(folder, state, sha((root / POLICY).read_bytes()))


def check_builder(android):
    require(os.getuid() != 0 and pwd.getpwuid(os.getuid()).pw_name == "builder"
            and android.resolve() == android and Path("/work/integrated").is_file(),
            "Need an unprivileged builder on an integrated cold restore")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="modify disposable restore and compile")
    parser.add_argument("--from-baseline", action="store_true", help="retry after clean source restoration")
    args = parser.parse_args()
    android = Path("/work/android")
    root = android / "frameworks/base"
    check_builder(android)
    check_dependency(android / "packages/apps/FaceUnlock")
    verify(root, "baseline" if args.from_baseline else "cold")
    feature_input(android)
    print("Preflight passed", flush=True)
    if not args.build:
        return
    result = Path("/work/services-results")
    result.mkdir(mode=0o700)
    if not args.from_baseline:
        restore(root)
    feature_input(android, restore=True)
    base = build(android, result, "baseline")
    git(root, "apply", "--whitespace=error", PATCH)
    button = build(android, result, "button")
    require(base["dex"] != button["dex"], "Unchanged services DEX")
    report = json.dumps({"revision": REV, "baseline": base, "button": button,
                         "changed": [k for k in OUTPUTS if base["files"][k] != button["files"][k]]},
                        sort_keys=True, indent=2)
    (result / "comparison.json").write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    main()
