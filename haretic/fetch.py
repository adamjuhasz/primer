"""Verify pinned Haretic host fixtures. Use --fetch to retrieve missing Java files."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
DEST = HERE.parent / ".local/framework"
MAX_BYTES = 512 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing fixtures only")
    args = parser.parse_args()
    sources = json.loads((HERE / "sources.json").read_text())
    projects = sources["projects"]
    manifest = ET.parse(HERE / "primer.xml")
    entries = [item for item in manifest.getroot() if item.tag in ('project', 'extend-project')]
    # SchemeHaretic and TonalPalette.shifted must be selected together.
    removed = [item.attrib for item in manifest.findall('remove-project')]
    if removed != [
        {'name': 'LineageOS/android_frameworks_libs_systemui', 'path': 'frameworks/libs/systemui'},
        {'name': 'platform/external/libmonet', 'path': 'external/libmonet'},
    ]:
        raise SystemExit("Unexpected theme project replacements")
    if len(entries) + len(removed) != len(manifest.getroot()):
        raise SystemExit("Unexpected manifest directive")
    pins = {element.attrib["path"]: {"repository": element.attrib["name"],
                                    "revision": element.attrib["revision"]}
            for element in entries}
    if pins != projects or len(entries) != len(projects):
        raise SystemExit("Manifest and source pins disagree")
    project = projects["frameworks/base"]
    files = sources["frameworkFiles"]
    base = f"https://raw.githubusercontent.com/{project['repository']}/{project['revision']}"
    for name, expected in files["sha256"].items():
        if Path(name).name != name or not name.endswith(".java"):
            raise SystemExit("Invalid fixture filename")
        target = DEST / name
        if target.is_symlink() or DEST.is_symlink():
            raise SystemExit(f"Refusing symlink: {target}")
        missing = not target.exists()
        if missing:
            if not args.fetch:
                raise SystemExit(f"Missing {target}. Run with --fetch to retrieve it.")
            with urlopen(f"{base}/{files['directory']}/{name}", timeout=20) as response:
                data = response.read(MAX_BYTES + 1)
        else:
            with target.open("rb") as source:
                data = source.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"Source mismatch: {name}")
        if missing:
            DEST.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(data)
        print(f"Verified {name}")


if __name__ == "__main__":
    main()
