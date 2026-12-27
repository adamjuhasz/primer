"""Read recent macOS USB events, including boot stages missed by live snapshots.

An event identifies an interface, never a trusted device or permission to write.
"""
import re
import subprocess


def events(lines):
    pattern = re.compile(
        r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+) .*?\b(Added|Removed)\b"
        r".*?\[USB\]\[\s*(MT65xx Preloader|rabbit r1)\s*\]\s*\(\s*0,\s*0,\s*0\)"
    )
    for line in lines:
        match = pattern.search(line)
        if match:
            yield match.groups()


if __name__ == "__main__":
    result = subprocess.run(
        ["/usr/bin/log", "show", "--last", "1h", "--style", "compact", "--info",
         "--predicate", 'process == "icdd" AND (eventMessage CONTAINS "MT65xx Preloader" '
         'OR eventMessage CONTAINS "rabbit r1")'],
        check=True, text=True, capture_output=True, timeout=30,
    )
    rows = list(events(result.stdout.splitlines()))
    if not rows:
        raise SystemExit("No matching macOS events found. USB state unknown.")
    for row in rows:
        print(*row)
