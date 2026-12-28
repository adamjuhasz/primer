"""Compare public Haretic metadata with local pins. Report differences for review only."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
RELEASE = "newest dated release tag"


def remote_ref(repo, branch):
    """Public Git ref discovery. No clone, credential helper or private checkout."""
    ref = "HEAD" if branch == "default branch" else "refs/heads/" + branch
    if branch == RELEASE:
        ref = "refs/tags/haretic-*"
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(PATH=os.environ["PATH"], HOME=tmp, GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
        reply = subprocess.run(["git", "-c", "credential.helper=", "ls-remote", "--exit-code",
                                f"https://github.com/{repo}.git", ref],
                               cwd=tmp, env=env, capture_output=True, text=True, timeout=15, check=True)
    return parse_reply(reply.stdout, ref)


def parse_reply(text, ref):
    if ref.startswith("refs/tags/"):
        tags = []
        for line in text.splitlines():
            sha, name = line.split("\t")
            if not re.fullmatch(r"[0-9a-f]{40}", sha) or not name.startswith("refs/tags/"):
                raise ValueError("unexpected release ref")
            if name.endswith("^{}"):
                continue
            tag = name.removeprefix("refs/tags/")
            if not re.fullmatch(r"haretic-[0-9]{8}-[0-9]{4}-[A-Za-z0-9._-]+", tag):
                raise ValueError("unrecognized release tag")
            tags.append(tag)
        return max(tags)
    head, exact = text.strip().split("\t")
    if exact != ref:
        raise ValueError("unexpected Git ref")
    return head


def targets(sources, overlay, resolved):
    release = sources["privateRelease"]["source"]
    prefix = "https://github.com/haretic/release/releases/tag/"
    if not release.startswith(prefix):
        raise ValueError("unexpected release source")
    yield "release", "haretic/release", release[len(prefix):], RELEASE
    for key in ("kernelExperiment", "manifest"):
        pin = sources[key]
        yield key, pin["repository"], pin["revision"], "default branch"

    entries = [e for e in overlay if e.tag in ("project", "extend-project")]
    pins = {e.get("path"): {"repository": e.get("name"), "revision": e.get("revision")}
            for e in entries}
    if pins != sources["projects"] or len(entries) != len(pins):
        raise ValueError("Manifest and source pins disagree")
    for entry in entries:
        repo = entry.attrib["name"]
        if repo.startswith("haretic/"):
            upstream = entry.attrib["upstream"]
            if not upstream.startswith("refs/heads/"):
                raise ValueError("expected a Haretic branch")
            yield entry.attrib["path"], repo, entry.attrib["revision"], upstream.removeprefix("refs/heads/")

    for path, (repo, revision, branch) in resolved.items():
        if path not in pins and repo.startswith("haretic/"):
            yield path, repo, revision, branch


def compare(repo, pin, branch, lookup):
    if not re.fullmatch(r"haretic/[a-zA-Z0-9_.-]+", repo):
        raise ValueError("invalid repository")
    base = "https://github.com/" + repo
    if branch == RELEASE:
        tag = lookup(repo, branch)
        if not all(re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", t) for t in (pin, tag)):
            raise ValueError("invalid tag")
        return tag, base + "/releases/tag/" + tag

    if branch == "-" or (branch != "default branch" and
                         not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", branch)):
        raise ValueError("invalid branch")
    head = lookup(repo, branch)
    if not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (pin, head)):
        raise ValueError("invalid commit")
    return head, f"{base}/compare/{pin}...{head}"


def check(sources, overlay, resolved, lookup=remote_ref):
    counts = {"SAME": 0, "DIFFERENT": 0, "UNKNOWN": 0}
    for label, repo, pin, branch in list(targets(sources, overlay, resolved)):
        try:
            observed, link = compare(repo, pin, branch, lookup)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError, KeyError, TypeError, RecursionError) as error:
            reason = type(error).__name__
            print(f"UNKNOWN {label} ({branch}) {reason}")
            counts["UNKNOWN"] += 1
            continue
        state = "SAME" if observed == pin else "DIFFERENT"
        counts[state] += 1
        print(f"{state} {label} ({branch}) {pin} -> {observed}")
        if state == "DIFFERENT":
            print("  " + link)
    print(", ".join(f"{count} {state}" for state, count in counts.items()))
    return 2 if counts["UNKNOWN"] else int(bool(counts["DIFFERENT"]))


def main():
    argparse.ArgumentParser(description=__doc__, epilog=(
        "Exit 0 for identical pins, 1 for differences, 2 for incomplete checks."
    )).parse_args()
    try:
        sources = json.loads((HERE / "sources.json").read_text())
        overlay = ET.parse(HERE / "primer.xml").getroot()
        if __package__:
            from .manifest_lock import read_lock, verify_pins
        else:
            from manifest_lock import read_lock, verify_pins
        resolved = read_lock()
        verify_pins(resolved, sources)
        return check(sources, overlay, resolved)
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError):
        print("UNKNOWN Invalid or inconsistent local pins")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
