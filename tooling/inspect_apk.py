"""Check built binaries (including the minified unsigned release)."""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
from subprocess import check_output, run
import re
import os

tools = Path(os.environ['ANDROID_HOME'])/'build-tools/35.0.0'
key = Path('contracts/TEST.der').read_bytes()
for variant,apk in [('debug','debug/app-debug.apk'),('release','release/app-release-unsigned.apk')]:
    path=Path('android/app/build/outputs/apk')/apk
    manifest=check_output([tools/'aapt','dump','xmltree',path,'AndroidManifest.xml'],text=True)
    signed=run([tools/'apksigner','verify',path],capture_output=True).returncode==0
    print(variant,path,path.stat().st_size,sha256(path.read_bytes()).hexdigest(),'signed',signed)
    if ('E: uses-permission' in manifest or 'E: uses-feature' in manifest or 'E: service' in manifest
        or 'E: provider' in manifest or manifest.count('E: activity')!=1 or signed!=(variant=='debug')
        or 'org.primer.book.BookActivity' not in manifest or not re.search('android:allowBackup.*0x0$',manifest,re.M)):
        raise ValueError(manifest)
    with ZipFile(path) as z:
        font = Path('android/app/src/main/res/font/primer_story.ttf').read_bytes()
        if not any(z.read(name) == font for name in z.namelist() if name.endswith('.ttf')):
            raise ValueError('Expected the intact Primer Story font')
        if any(b'FaultApplication' in z.read(name) or b'test-crash-once' in z.read(name) for name in z.namelist()):
            raise ValueError('Unexpected fault harness')
        if variant=='debug':
            if z.read('assets/TEST.der')!=key or 'PrimerAdmin' not in manifest:
                raise ValueError('Debug fixture setup failed')
        else:
            if any(k in manifest for k in ('debuggable','E: receiver','HOME','BIND_DEVICE_ADMIN','E: instrumentation')):
                raise ValueError(manifest)
            for entry in z.namelist():
                data=z.read(entry)
                if entry.startswith(('assets/', 'lib/')) or any(k in data for k in
                    [key,b'test-v1',b'TEST.der',b'incoming.primer',b'PrimerAdmin',b'org/primer/policy',
                     b'simulate-missing-key',b'restart-test-book',b'rollback-test-book',b'OPENROUTER']):
                    raise ValueError('Unexpected release payload: '+entry)
            print(manifest)
