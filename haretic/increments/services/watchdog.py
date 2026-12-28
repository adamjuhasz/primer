"""Build the isolated watchdog increment after a successful services.py comparison."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import services as s
else:
    import services as s


PRISTINE_ATM = "4c0e1bbc9c6deaac4b7eeb5d5d9e84b264a833da006fdb6e7760ba35ad9d8347"
HEARTBEAT_HASH = "d4bd056ca7fb8b318ae4eddc40a5894824081965e04cd8beda915b33cd437573"


def preflight(android, result):
    root = android / "frameworks/base"
    s.check_dependency(android / "packages/apps/FaceUnlock")
    s.verify(root, "button")
    s.require(result.resolve() == result and result.is_dir(), "Missing services results")
    for name in ("watchdog", "watchdog.json"):
        path = result / name
        s.require(not path.exists() and not path.is_symlink(), f"Existing {path}")
    comparison = result / "comparison.json"
    s.require(comparison.is_file() and not comparison.is_symlink(), "Missing comparison")
    previous = json.loads(comparison.read_text())
    pristine = s.sha(s.git(root, "show", "HEAD:" + s.POLICY))
    base = s.inspect_outputs(result / "baseline", "baseline", pristine)
    policy = s.sha((root / s.POLICY).read_bytes())
    button = s.inspect_outputs(result / "button", "button", policy)
    changed = [name for name in s.OUTPUTS if base["files"][name] != button["files"][name]]
    s.require(base["dex"] != button["dex"] and previous == {
        "revision": s.REV, "baseline": base, "button": button, "changed": changed,
    }, "Invalid baseline/button comparison")
    live = android / "out/target/product/r1/system/framework"
    s.require(s.inspect_outputs(live, "button", policy) == button, "Live button outputs differ")

    atm = root / s.ATM
    s.require(atm.resolve() == atm and s.sha(atm.read_bytes()) == PRISTINE_ATM, "Unexpected ATM")
    s.require(s.sha(s.HEARTBEAT.read_bytes()) == HEARTBEAT_HASH, "Unexpected heartbeat patch")
    for name, source in s.WATCHDOG_FILES.items():
        s.require(s.sha(source.read_bytes()) == s.WATCHDOG_HASHES[name], f"Unexpected {source}")
        target = root / name
        s.require(not target.exists() and not target.is_symlink(), f"Existing {target}")
    s.git(root, "apply", "--check", "--whitespace=error", s.HEARTBEAT)
    return button


def run(android, result, build):
    button = preflight(android, result)
    print("Watchdog preflight passed", flush=True)
    if not build:
        return
    root = android / "frameworks/base"
    s.git(root, "apply", "--whitespace=error", s.HEARTBEAT)
    for name, source in s.WATCHDOG_FILES.items():
        with (root / name).open("xb") as target:
            target.write(source.read_bytes())
    watchdog = s.build(android, result, "watchdog")
    s.require(button["dex"] != watchdog["dex"], "Unchanged services DEX")
    report = json.dumps({
        "revision": s.REV, "button": button, "watchdog": watchdog,
        "changed": [name for name in s.OUTPUTS if button["files"][name] != watchdog["files"][name]],
        "inputs": {"heartbeat.patch": HEARTBEAT_HASH, **s.WATCHDOG_HASHES},
    }, sort_keys=True, indent=2)
    with (result / "watchdog.json").open("x") as output:
        output.write(report + "\n")
    print(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="modify disposable restore and compile")
    args = parser.parse_args()
    android = Path("/work/android")
    s.check_builder(android)
    run(android, Path("/work/services-results"), args.build)


if __name__ == "__main__":
    main()
