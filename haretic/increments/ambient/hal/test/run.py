"""Compile the actual meter against pinned Android interfaces and host fakes."""
from pathlib import Path
import shutil
import subprocess
import tempfile

here = Path(__file__).resolve().parent
sdk = here.parents[4] / '.local/increments/lightlab/sdk/include'
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    for group in ('hardware', 'cutils', 'system', 'vndk'):
        shutil.copytree(sdk / group, work / group)
    (work / 'android').mkdir()
    for name in ('hardware_buffer.h', 'data_space.h', 'rect.h'):
        shutil.copyfile(sdk / 'android' / name, work / 'android' / name)
    exe = work / 'test'
    subprocess.run(['clang', '-std=c11', '-DMETER_TEST', '-D_DARWIN_C_SOURCE',
                    '-D__INTRODUCED_IN(x)=', '-D__ANDROID_API__=35',
                    '-isystem', work, '-g', '-fsanitize=address,undefined',
                    '-fno-sanitize-recover=all', '-pthread',
                    here / 'test.c', here.parent / 'meter.c', '-o', exe], check=True)
    subprocess.run([exe], check=True, timeout=15)
