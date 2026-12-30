"""Offline checks of local Markdown references, guide reachability and acceptance gates."""
from collections import Counter
from pathlib import Path
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

INDEX = "docs/README.md"
LEDGER = "docs/STATUS.md"
GATES = [f"{group}{i:02}" for group, count in (("H", 8), ("E", 5), ("R", 4))
         for i in range(1, count + 1)]
LINKS = re.compile(
    r"""\]\(\s*(?:<([^>]+)>|((?:[^\s()]|\([^()]*\))+))"""
    r"""|<\w+\b[^>]*?\s+src\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", re.I)


def markdown(text):
    """Skip fenced examples, comments and inline code before scanning."""
    fence = None
    for line in re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = None
        elif marker:
            fence = marker[1]
        else:
            yield re.sub(r"(`+).*?\1", "", line)


def headings(lines):
    result = set()
    for line in lines:
        match = re.match(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if not match:
            continue
        base = re.sub(r"[^\w -]", "", match[1].lower()).replace(" ", "-")
        slug = base
        suffix = 0
        while slug in result:
            suffix += 1
            slug = f"{base}-{suffix}"
        result.add(slug)
    return result


def check():
    raw = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    files = {p for p in raw.decode().split("\0") if p and Path(p).is_file()}
    directories = {str(parent) for p in files for parent in Path(p).parents}
    guides = {p: list(markdown(Path(p).read_text())) for p in sorted(files)
              if p.endswith(".md") and p != "DECISIONS.md"}
    anchors = {p: headings(lines) for p, lines in guides.items()}
    graph = {p: set() for p in guides}
    errors = []
    count = 0
    for source, lines in guides.items():
        for line in lines:
            for match in LINKS.finditer(line):
                ref = next(x for x in match.groups() if x is not None)
                url = urlsplit(ref)
                if url.scheme or url.netloc:
                    continue
                count += 1
                target = posixpath.normpath(posixpath.join(posixpath.dirname(source), unquote(url.path)))
                if not url.path:
                    target = source
                if target not in files and target not in directories:
                    errors.append(f"{source}: missing {ref}")
                elif target in guides:
                    graph[source].add(target)
                    if url.fragment and unquote(url.fragment) not in anchors[target]:
                        errors.append(f"{source}: missing heading {ref}")

    pending = [INDEX]
    reached = set()
    while pending:
        source = pending.pop()
        if source not in reached:
            reached.add(source)
            pending.extend(graph.get(source, ()))
    for guide in sorted(guides.keys() - reached):
        errors.append(f"{guide}: unreachable from {INDEX}")

    rows = [m[1] for line in guides.get(LEDGER, [])
            if (m := re.match(r"^\s*\|\s*([HER]\d+)\s*\|\s*\S[^|]*\|\s*\S", line))]
    if Counter(rows) != Counter(GATES):
        errors.append(f"{LEDGER}: expected exactly {', '.join(GATES)}; found {', '.join(rows)}")
    for error in errors:
        print(error, file=sys.stderr)
    print(f"{len(guides)} guides, {count} local references, {len(rows)} ledger rows, {len(errors)} errors")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(check())
