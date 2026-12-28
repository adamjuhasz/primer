"""Compare a local repo manifest -r export against reviewed project identities."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
LOCK = HERE / "resolved.lock"
ALIASES = {
    "frameworks/libs/systemui": "LineageOS/android_frameworks_libs_systemui",
    "external/libmonet": "platform/external/libmonet",
}


def validate(rows):
    projects = {}
    for path, name, revision, branch in rows:
        for value in (path, name):
            if not re.fullmatch(r"[a-zA-Z0-9_+./-]{1,512}", value) or any(
                part in ("", ".", "..", ".git", ".repo") for part in value.split("/")
            ):
                raise ValueError("unsafe project path or name")
        if not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError("expected a full commit SHA")
        if branch != "-" and not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", branch):
            raise ValueError("invalid upstream branch")
        if path in projects:
            raise ValueError("duplicate project path")
        projects[path] = (name, revision, branch)
    if not projects:
        raise ValueError("empty manifest")
    return projects


def resolve(root, sources):
    if root.tag != "manifest" or any(
        entry.tag not in ("project", "remote", "default", "contactinfo") for entry in root
    ):
        raise ValueError("expected a resolved repo manifest")
    rows = []
    overlay = ET.parse(HERE / "primer.xml")
    branches = {entry.get("path"): entry.get("upstream") for entry in overlay.getroot()
                if entry.tag in ("project", "extend-project")}
    for project in root.findall("project"):
        if project.find("project") is not None:
            raise ValueError("nested project")
        name = project.attrib["name"]
        path = project.get("path", name)
        revision = project.attrib["revision"]
        upstream = project.get("upstream", "")
        if ALIASES.get(path) == name:
            pin = sources["projects"][path]
            if pin["revision"] == revision:
                name = pin["repository"]
                # The historical checkout retained the original upstream ref.
                upstream = branches[path]
        branch = "-"
        if name.startswith("haretic/") and upstream.startswith("refs/heads/"):
            branch = upstream.removeprefix("refs/heads/")
        rows.append((path, name, revision, branch))
    return validate(rows)


def read_lock(path=LOCK):
    with path.open() as stream:
        return validate(line.rstrip("\n").split("\t") for line in stream)


def write_lock(path, projects):
    with path.open("x") as stream:
        for project, fields in sorted(projects.items()):
            print(project, *fields, sep="\t", file=stream)


def verify_pins(projects, sources):
    for group in ("projects", "excluded"):
        for path, pin in sources[group].items():
            if projects.get(path, ())[:2] != (pin["repository"], pin["revision"]):
                raise ValueError("reviewed lock disagrees with sources.json at " + path)


def overlay(path, projects, sources):
    """Pin inherited projects without replacing upstream remotes, groups or copy rules."""
    verify_pins(projects, sources)
    manifest = ET.Element("manifest")
    for project, (name, revision, branch) in sorted(projects.items()):
        if project in sources["projects"] or project in sources["excluded"]:
            continue
        entry = ET.SubElement(manifest, "extend-project", name=name, path=project, revision=revision)
        if branch != "-":
            entry.set("upstream", "refs/heads/" + branch)
    ET.indent(manifest)
    with path.open("xb") as stream:
        ET.ElementTree(manifest).write(stream, encoding="utf-8")
        stream.write(b"\n")
    print(f"Wrote {len(manifest)} inherited project pins to {path}")


def category(path):
    if "firmware" in path:
        return "firmware"
    if "kernel" in path:
        return "kernel"
    return path.split("/")[0]


def compare(reviewed, candidate):
    changes = Counter()
    for path in sorted(reviewed.keys() | candidate.keys()):
        old, new = reviewed.get(path), candidate.get(path)
        if old == new:
            continue
        action = "added" if old is None else "removed" if new is None else "changed"
        changes[action] += 1
        print(f"{action} [{category(path)}] {path}: {' '.join(old or ())} -> {' '.join(new or ())}")
    print(f"{len(reviewed)} reviewed, {len(candidate)} observed, "
          f"{changes['added']} added, {changes['removed']} removed, {changes['changed']} changed")
    return int(bool(changes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("manifest", type=Path, nargs="?", help="Local repo manifest -r XML")
    mode.add_argument("--overlay", type=Path, help="Generate a new local manifest for the inherited pins")
    parser.add_argument("--write", type=Path, help="Write candidate to a new file only")
    args = parser.parse_args()
    if args.overlay and args.write:
        parser.error("--write requires a candidate manifest")
    try:
        sources = json.loads((HERE / "sources.json").read_text())
        reviewed = read_lock()
        if args.overlay:
            overlay(args.overlay, reviewed, sources)
            return 0
        candidate = resolve(ET.parse(args.manifest).getroot(), sources)
        verify_pins(reviewed, sources)
        if args.write:
            write_lock(args.write, candidate)
        return compare(reviewed, candidate)
    except (OSError, ValueError, KeyError, ET.ParseError) as error:
        parser.exit(2, f"Cannot check manifest: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
