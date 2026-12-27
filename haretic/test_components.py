"""Run synthetic boot and battery checks against the pinned, patched device tree."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aarch64', action='store_true',
                        help='Cross-compile static Linux ARM64 binaries and run with qemu-aarch64')
    args = parser.parse_args()
    compiler = 'aarch64-linux-gnu-g++' if args.aarch64 else 'c++'
    runner = ['qemu-aarch64'] if args.aarch64 else []
    for tool in [compiler, *runner]:
        if not shutil.which(tool):
            parser.error(f'Missing {tool}')

    build.prepare(False)
    with tempfile.TemporaryDirectory(dir=build.CACHE) as path:
        root = Path(path)
        device = build.stage(root)
        for name, source in [('boot', 'boot/Control.cpp'), ('health', 'health/Readiness.cpp')]:
            binary = root / f'{name}_test'
            test = build.HERE / 'linux' / f'{name}_test.cpp'
            flags = ['-std=c++17', '-Wall', '-Wextra', '-Werror']
            if args.aarch64:
                flags.append('-static')
            print(f'Running {name} checks with {compiler}', flush=True)
            subprocess.run([compiler, *flags, '-I', device, test, device / source, '-o', binary],
                           check=True, timeout=120)
            subprocess.run([*runner, binary], check=True, timeout=30)


if __name__ == '__main__':
    main()
