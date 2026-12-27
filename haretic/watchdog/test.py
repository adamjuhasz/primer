#!/usr/bin/env python3
"""Compile the watchdog against deterministic Android fakes and run host tests."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    home = os.environ.get('JAVA_HOME')
    if not home:
        brew = Path('/opt/homebrew/opt/openjdk@17')
        javac = brew / 'bin/javac' if (brew / 'bin/javac').is_file() else shutil.which('javac')
        if not javac:
            raise SystemExit('Set JAVA_HOME to JDK 17')
        home = Path(javac).resolve().parents[1]
    tools = Path(home) / 'bin'
    sources = [*sorted(HERE.glob('*.java')), *sorted((HERE / 'tests').rglob('*.java'))]
    with tempfile.TemporaryDirectory(prefix='primer-watchdog-') as output:
        subprocess.run([tools / 'javac', '--release', '17', '-d', output, *sources], check=True)
        for name in ('RebootGuardTest', 'PrimerWatchdogTest'):
            subprocess.run([tools / 'java', '-ea', '-cp', output, 'com.android.server.wm.' + name],
                           check=True, timeout=30)


if __name__ == '__main__':
    main()
