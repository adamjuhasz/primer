"""Report actual recorded command outcomes without inferring release readiness."""
import hashlib
import os
import re
import json
from pathlib import Path
from subprocess import check_output, run as execute
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

def digest(path):
    with path.open('rb') as stream:
        return dict(path=str(path),bytes=path.stat().st_size,
                    sha256=hashlib.file_digest(stream,'sha256').hexdigest())

runs=[]
history=Path('.local/history.tsv')
for row in (history.read_text().splitlines() if history.exists() else []):
    stamp,commit,target,code,log,*extra=row.split('\t')
    if target=='evidence':
        continue
    run=dict(startUtc=stamp,commit=commit,command='make '+target,exitCode=int(code),
             log=log,logPresent=Path(log).is_file())
    if extra and extra[0]:
        run['avd']=extra[0]
    runs.append(run)

junit={}
for module,task in [('core','test'),('content','test'),('illustrations','testReleaseUnitTest'),
                    ('speech','testReleaseUnitTest'),('app','testDebugUnitTest'),
                    ('app','testConnectedLabUnitTest'),('app','testVoiceLabUnitTest')]:
    for file in Path(f'android/{module}/build/test-results/{task}').glob('TEST-*.xml'):
        suite=ET.parse(file).getroot()
        # Different app variants can run suites with the same class name.
        name = suite.get('name')
        key = f'{task}/{name}' if module == 'app' else name
        junit[key]={k:suite.get(k) for k in ('timestamp','tests','skipped','failures','errors')}

artifacts=[Path('fixtures/packs/demo.primer'),Path('android/app/build/outputs/apk/debug/app-debug.apk'),
           Path('android/app/build/outputs/apk/release/app-release-unsigned.apk'),
           Path('android/app/build/outputs/apk/fault/app-fault.apk'),
           Path('android/probe/build/outputs/apk/androidTest/debug/probe-debug-androidTest.apk')]
artifacts.extend(Path(f'android/app/build/outputs/apk/{variant}/app-{variant}.apk')
                 for variant in ('stockLab','stockFault','connectedLab'))
# The speech model is an optional, separate download.
voice=Path('android/app/build/outputs/apk/voiceLab/app-voiceLab.apk')
if voice.is_file():
    artifacts.append(voice)
metadata=artifacts[1].with_name('output-metadata.json')
report=dict(at=datetime.now(timezone.utc).isoformat(),
            head=check_output(['git','rev-parse','HEAD'],text=True).strip(),
            dirty=bool(check_output(['git','status','--porcelain'])),
            version=json.loads(metadata.read_text())['elements'][0]['versionName'] if metadata.exists() else None,
            note='Command exit codes only. Review docs/STATUS.md for gate decisions and build logs for signature checks.',
            artifacts=[digest(p) for p in artifacts if p.exists()],
            haretic=[digest(p) for p in (Path('.local/haretic/PrimerOS-source.zip'),
                Path('android/app/build/outputs/apk/appliance/app-appliance-unsigned.apk'),
                Path('android/app/build/outputs/apk/lab/app-lab.apk')) if p.is_file()],
            kernelExperiment=[digest(p) for name in ('Image.gz', 'mt6765-rabbit-r1.dtb', 'kernel.config',
                    'modules.tar.gz', 'modules.info', 'linux-tests.log')
                if (p := Path('.local/daytona/results') / name).is_file()],
            virtualLinux=[digest(p) for p in sorted(Path('.local/minimal').glob('*.iso')) if p.is_file()],
            missing=[str(p) for p in artifacts if not p.exists()],
            junit=junit,runs=runs,
            captures=[digest(p) for p in sorted(Path('.local/evidence').rglob('*')) if p.is_file()])
# Gate decisions come from the reviewed ledger, never from tool exit codes.
report['reviewedGates'] = dict(re.findall(
    r'^\| ([HER][0-9]{2}) \| ([A-Z_]+) \|', Path('docs/STATUS.md').read_text(), re.M))
signer=Path(os.environ['ANDROID_HOME'])/'build-tools/35.0.0/apksigner'
for artifact in report['artifacts'] + report['haretic']:
    if artifact['path'].endswith('.apk'):
        artifact['signatureVerified']=execute([signer,'verify',artifact['path']],capture_output=True,
                                         timeout=30).returncode==0
output=Path('bench/results/evidence.json')
output.write_text(json.dumps(report,indent=2)+'\n')
print(output,'head',report['head'],'version',report['version'])
for entry in report['artifacts'] + report['haretic']:
    print(entry)
for run in runs:
    print(run['startUtc'],run['commit'],run['command'],'exit',run['exitCode'],run['log'])
print(report['reviewedGates'])
print(report['note'])
if report['missing'] or not junit:
    raise SystemExit('Incomplete evidence, run make test-host build build-stock-lab')
