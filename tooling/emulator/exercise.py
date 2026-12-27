import hashlib
import json
import subprocess
import os
import re
import struct
import sys
import time
from pathlib import Path
from guard import Device, ROOT, LOCAL, FAULT_PROFILES, READER_PROFILES

PKG = 'org.primer.book'
ACTIVITY = PKG+'/.BookActivity'
STOCK_HOME = PKG+'/.HomeActivity'


def home_component(serial):
    return STOCK_HOME if serial == 'emulator-5602' else ACTIVITY


APK = ROOT/'android/app/build/outputs/apk'
PACK = ROOT/'fixtures/packs/demo.primer'
OUT = LOCAL/'evidence'
OUT.mkdir(parents=True, exist_ok=True)

def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)

def shot(d, name):
    png = d.run('exec-out','screencap','-p')
    require(png.startswith(b'\x89PNG') and struct.unpack('>II',png[16:24])==(480,640),'Wrong screenshot size')
    (OUT/f'{d.name}-{name}.png').write_bytes(png)

def awake(d):
    d.shell('input','keyevent','KEYCODE_WAKEUP')
    d.shell('wm','dismiss-keyguard')

def install(d, tests=False):
    awake(d)
    variant = 'fault' if d.serial in FAULT_PROFILES else 'debug'
    for file in [f'{variant}/app-{variant}.apk']+(['androidTest/debug/app-debug-androidTest.apk'] if tests else []):
        result = d.run('install','--no-incremental','-r','-t',str(APK/file),timeout=60)
        require(b'Success' in result, 'APK install failed')

def stage(d, data):
    d.shell('am','force-stop',PKG)
    require(len(data)<=60*1024*1024, 'Too large')
    d.run('shell','-T','run-as',PKG,'sh','-c',"'mkdir -p files && cat >files/incoming.primer'",data=data)

def trace(d):
    pid = d.shell('pidof',PKG)
    require(pid.isdecimal(),'No reader process')
    return d.run('logcat','-d','--pid='+pid,'-v','brief','Primer:D','*:S').decode()

def launch(d, expected='PAGE', cold=False):
    if cold:
        d.shell('am','force-stop',PKG)
    start = time.monotonic()
    result = d.shell('am','start','-W','-n',ACTIVITY)
    require('Status: ok' in result,result)
    for _ in range(70):
        log = trace(d)
        states = re.findall(r'draw mode=(\w+) page=(\d+) count=(\d+)',log)
        if states and (states[-1][0] == expected or (expected is None and states[-1][0] in ('PAGE','END'))):
            print(d.name,states[-1],'host elapsed',round(time.monotonic()-start,3),flush=True)
            return states[-1]
        if states and states[-1][0] in ('FALLBACK','END') and states[-1][0] != expected:
            break
        time.sleep(.2)
    raise RuntimeError(log[-2400:])

def check_reader_focus(d):
    if d.api == 36:
        windows = d.shell('dumpsys','window','displays')
        if any('mCurrentFocus=' in line and 'ImmersiveModeConfirmation' in line
               for line in windows.splitlines()):
            # Record first-use Android UI on the non-kiosk test AVD only.
            shot(d,'immersive-prompt')
            require(d.shell('wm','density') == 'Physical density: 240','Inspect first-use prompt manually')
            print('Observed Android immersive confirmation. Acknowledging on API 36 test profile.')
            d.shell('input','tap','392','308')
            time.sleep(.5)
    require(focused(d),'Reader does not own focus')

def activate(d, path):
    require(path.is_file() and path.stat().st_size <= 60*1024*1024, 'Invalid TEST file')
    subprocess.run(['node','parent-tools/src/cli.ts','verify','--pack',str(path)],check=True,timeout=30)
    data=path.read_bytes()
    # Verified STORE profile has the manifest first, with no extra header fields.
    length=int.from_bytes(data[18:22],'little')
    manifest=data[43:43+length]
    digest=hashlib.sha256(manifest).hexdigest()
    count=len(json.loads(manifest)['pages'])
    install(d)
    restart(d)
    stage(d,data)
    require(launch(d)[1:]==('0',str(count)),'Wrong page or collection')
    pointer=d.run('exec-out','run-as',PKG,'cat','files/books/state').split(b'\n')[0]
    require(pointer.endswith(('='+digest).encode()),'Selected book differs from requested TEST pack')
    time.sleep(.4)
    check_reader_focus(d)
    return count

def demo(d):
    path=Path(os.environ.get('PACK',str(PACK)))
    count = activate(d,path)
    shot(d,'demo')
    print(f'Active signed TEST manifest verified. Displaying page 1 of {count}.')

def review_demo(d):
    require(d.api==36,'Reserve API 36 for review roundtrip')
    activate(d,PACK)
    subprocess.run(['node','parent-tools/test/export-review.ts'],check=True,timeout=30)
    require(activate(d,LOCAL/'reviewed-test.primer')==3,'Missing mock review output')
    shot(d,'review0')
    for page in range(1,4):
        d.shell('input','tap','240','320')
        time.sleep(.4)
        mode='PAGE' if page<3 else 'END'
        require(f'draw mode={mode} page={page} count=3' in trace(d),'Unexpected page')
        shot(d,'review'+str(page))
    # Explicitly restore only the retained verified demo after this test.
    restart(d)
    d.shell('run-as',PKG,'mkdir','files/rollback-test-book')
    require(launch(d)[1:]==('0','100'),'Could not restore the retained demo')

def restart(d):
    d.shell('am','force-stop',PKG)
    d.shell('run-as',PKG,'mkdir','-p','files/restart-test-book')

def instrument(d, test, package=PKG, timeout=130):
    result = d.shell('am','instrument','-w','-e','class',package+'.'+test,
                     package+'.test/androidx.test.runner.AndroidJUnitRunner',timeout=timeout)
    print(result,flush=True)
    require('OK (1 test)' in result and 'FAILURES' not in result,test+' failed')
    return result

def exercise(d):
    install(d,True)
    instrument(d,'ImportTest')
    restart(d)
    stage(d,PACK.read_bytes())
    require(launch(d)[1:] == ('0','100'),'Missing demo')
    time.sleep(.5)
    check_reader_focus(d)
    shot(d,'start')
    instrument(d,'ReplayTest#verticalWheel')
    instrument(d,'ReplayTest#playback')
    require(launch(d,'END',True)[1:] == ('100','100'),'Ending was not saved')
    time.sleep(.3)
    shot(d,'end')
    d.shell('input','keyevent','KEYCODE_DPAD_LEFT')
    time.sleep(.5)
    require('draw mode=PAGE page=99 count=100' in trace(d),'Wheel back failed')
    shot(d,'page99')
    for i in range(20):
        require(launch(d,cold=True)[1:] == ('99','100'),f'Lost position run {i+1}')
    stage(d,(ROOT/'contracts/vectors/tampered.primer').read_bytes())
    require(launch(d)[1:] == ('99','100') and 'staging rejected' in trace(d),'Tamper fallback failed')
    restart(d)
    d.shell('run-as',PKG,'mkdir','files/simulate-missing-key')
    try:
        launch(d,'FALLBACK')
        time.sleep(.4)
        shot(d,'fallback')
    finally:
        d.shell('run-as',PKG,'rmdir','files/simulate-missing-key')
    require(launch(d,cold=True)[1:] == ('0','100'),'Restart failed')
    try:
        for dpi in (160,240,320):
            d.shell('wm','density',str(dpi))
            time.sleep(1)
            require(launch(d,cold=True)[1:] == ('0','100'),'Density failure')
            time.sleep(.4)
            shot(d,str(dpi))
    finally:
        d.shell('wm','density','reset')
    print('Three densities, 20 force-stops, fallback and tamper checks complete')


def bench(d):
    sys.path.insert(0,str(ROOT))
    from bench.power.traces import percentiles
    install(d,True)
    restart(d)
    stage(d,PACK.read_bytes())
    require(launch(d)[1:] == ('0','100'),'No demo')
    warm = instrument(d,'ReplayTest#warm')
    (OUT/f'{d.name}-warm.txt').write_text(warm)
    require('input_to_draw n=200' in warm and 'idleMs=1000' in warm,'Incomplete warm trace')
    elapsed = []
    for _ in range(30):
        d.shell('am','force-stop',PKG)
        start = time.monotonic()
        require(launch(d)[1:] == ('0','100'),'Wrong starting page')
        elapsed.append((time.monotonic()-start)*1000)
    result = dict(kind='EMULATOR',unit='host wall ms incl. guard and ADB until PAGE draw log',
                  samples=elapsed,summary=percentiles(elapsed))
    print(result['summary'])
    (OUT/f'{d.name}-cold.json').write_text(json.dumps(result,indent=2))
    for service in ('meminfo','gfxinfo'):
        (OUT/f'{d.name}-{service}.txt').write_text(d.shell('dumpsys',service,PKG))
    power = d.shell('dumpsys','power')
    require(not any(PKG in line and 'WAKE_LOCK' in line for line in power.splitlines()), 'App wake lock')
    for service in ('alarm','jobscheduler'):
        report = d.shell('dumpsys',service)
        relevant = [s for s in report.splitlines() if PKG in s]
        print(service, 'package mentions',len(relevant),relevant[:4])


def focused(d):
    current = d.shell('dumpsys','window','displays')
    return any('mCurrentFocus=' in s and PKG+'/' in s for s in current.splitlines())

def verify_kiosk(d):
    state = d.shell('dumpsys','activity','activities')
    home = d.shell('cmd','package','resolve-activity','--brief','-a','android.intent.action.MAIN',
                   '-c','android.intent.category.HOME')
    status = [s.strip() for s in state.splitlines() if 'mLockTaskModeState' in s or 'ResumedActivity:' in s]
    print('HOME',home.splitlines()[-1],status,flush=True)
    require(home.splitlines()[-1] == home_component(d.serial) and 'mLockTaskModeState=LOCKED' in state,
            'No verified locked HOME')
    if d.serial == 'emulator-5602':
        resumed = [line for line in state.splitlines() if 'ResumedActivity:' in line]
        current = [line for line in d.shell('dumpsys', 'window', 'displays').splitlines()
                   if 'mCurrentFocus=' in line]
        require(len(resumed) == len(current) == 1
                and re.search(r'\bu0 org\.primer\.book/\.BookActivity(?:\s|})', resumed[0])
                and re.search(r'\bu0 org\.primer\.book/org\.primer\.book\.BookActivity}', current[0]),
                'Expected exactly one focused and resumed BookActivity')
    else:
        require(focused(d), 'Reader does not own focus')

def home_task(state, serial=None):
    # A preferred HOME intent can resolve correctly while Quickstep still owns
    # the live HOME task. Only trust the actual visible root after a cold boot.
    component = home_component(serial)
    return any('type=home' in line and 'visible=true' in line and
               re.search(r'(?:A=\d+:org\.primer\.book|I=' + re.escape(component) + r')(?:\s|})', line)
               for line in state.splitlines())


def verify_booted_reader(d):
    verify_kiosk(d)
    require(home_task(d.shell('dumpsys','activity','activities'), d.serial), 'Reader is not the live HOME task')
    require(re.search(r'draw mode=(PAGE|END) page=\d+ count=100\b', trace(d)), 'Missing boot draw')


def kiosk(d):
    require(d.serial == 'emulator-5578' or d.serial in FAULT_PROFILES,'Use a dedicated API 34 profile')
    owners = d.shell('dpm','list-owners')
    print('owners:',owners)
    fresh = PKG not in owners
    if fresh:
        require(os.getenv('PROVISION')=='yes','PROVISION=yes required for disposable DPC')
        require('no owners' in owners.lower(),'Expected no owners')
        accounts = d.shell('dumpsys','account')
        users = d.shell('pm','list','users')
        setup = d.shell('settings','get','secure','user_setup_complete')
        print('Setup flag',setup,'single user',users.count('UserInfo{')==1)
        require(re.findall(r'Accounts:\s*(\d+)',accounts)==['0'] and
                users.count('UserInfo{')==1 and 'UserInfo{0:' in users and setup in ('0','1'),
                'Require fresh AOSP with only user 0 and no accounts')
        packages = d.shell('pm','list','packages','-3')
        require(all(s in ('package:'+PKG,'package:org.primer.probe','package:org.primer.probe.test')
                    for s in packages.splitlines()),'Unexpected user packages')
        install(d)
        for apk in ('debug/probe-debug.apk','androidTest/debug/probe-debug-androidTest.apk'):
            path = ROOT/'android/probe/build/outputs/apk'/apk
            require(b'Success' in d.run('install','--no-incremental','-r','-t',str(path),timeout=60),'Probe install failed')
        stage(d,PACK.read_bytes())
        reply = d.shell('dpm','set-device-owner',PKG+'/org.primer.policy.PrimerAdmin')
        print(reply,flush=True)
        require('Success' in reply,'Platform rejected provisioning')
    if fresh:
        awake(d)
        launch(d,expected=None)
        time.sleep(1)
        print(trace(d)[-1600:])
        verify_kiosk(d)
        print('Provisional owner only. Cold boot into the persistent HOME before validation.', flush=True)
        d.stop()
        d.boot()
        time.sleep(2)
    try:
        verify_booted_reader(d)
    except Exception:
        shot(d,'unsafe-home')
        raise
    shot(d,'locked')
    if sys.argv[1] == 'provision-kiosk':
        print('Provisioning verified. Escape testing skipped.')
        return
    try:
        instrument(d,'EscapeTest','org.primer.probe',360)
        verify_kiosk(d)
        # No VIEW URL, account or content. Attempt local system Settings only.
        print(d.shell('am','start','-a','android.settings.SETTINGS'))
        time.sleep(.7)
        verify_kiosk(d)
        d.shell('input','keyevent','KEYCODE_SLEEP')
        time.sleep(1)
        d.shell('input','keyevent','KEYCODE_WAKEUP')
        time.sleep(1)
        verify_kiosk(d)
        shot(d,'after-probe')
    except Exception:
        for marker in ('quickstep', 'escape'):
            try:
                png = d.run('exec-out','run-as','org.primer.probe','cat',f'files/{marker}.png')
            except subprocess.CalledProcessError:
                continue
            if png.startswith(b'\x89PNG') and len(png)<4*1024*1024:
                (OUT/f'{d.name}-probe-{marker}.png').write_bytes(png)
        shot(d,'escape')
        raise


def cycles(d):
    require(d.api==34 and 'org.primer.policy.PrimerAdmin' in d.shell('dpm','list-owners'),'Need kiosk')
    verify_kiosk(d)
    starting = d.shell('cat','/proc/sys/kernel/random/boot_id')
    require(bool(re.fullmatch('[0-9a-f-]{36}', starting)), 'Missing boot ID')
    seen = {starting}
    for i in range(20):
        print('Cold boot',i+1,flush=True)
        d.stop()
        d.boot()
        time.sleep(2)
        try:
            boot = d.shell('cat','/proc/sys/kernel/random/boot_id')
            require(bool(re.fullmatch('[0-9a-f-]{36}', boot)) and boot not in seen, 'No distinct reboot')
            seen.add(boot)
            verify_booted_reader(d)
        except Exception:
            shot(d,'boot-failure')
            raise
    print('20 automatic kiosk boots passed')

def crashes(d):
    require(d.serial in FAULT_PROFILES, 'Use the dedicated fault AVD')
    require('versionName=0.1.0-dev-fault' in d.shell('dumpsys','package',PKG),'Wrong APK')
    verify_booted_reader(d)
    for i in range(20):
        pid = d.shell('pidof',PKG)
        require(pid.isdecimal(),'Missing reader')
        print('Crash injection',i+1,flush=True)
        d.shell('run-as',PKG,'mkdir','files/test-crash-once')
        start = time.monotonic()
        d.shell('am','start','-n',ACTIVITY)
        time.sleep(2)
        try:
            failure=d.run('logcat','-b','crash','-d','--pid='+pid).decode()
            require('Primer synthetic fault' in failure,'No exception observed')
            replacement = d.shell('pidof '+PKG+' || true')
            require(replacement.isdecimal() and replacement != pid,'Process did not restart')
            verify_booted_reader(d)
            print('Recovered by host check at',round(time.monotonic()-start,2),'s')
        except Exception:
            shot(d,'crash-failure')
            raise

if __name__=='__main__':
    target=Device(os.getenv('SERIAL'))
    commands = {
        'demo': demo, 'review-demo': review_demo, 'provision-kiosk': kiosk,
        'test-emulator': exercise, 'bench-emulator': bench, 'test-kiosk': kiosk,
        'test-boots': cycles, 'test-crashes': crashes,
    }
    if sys.argv[1] in ('demo', 'review-demo', 'test-emulator', 'bench-emulator'):
        require(target.serial in READER_PROFILES, 'Use a non-kiosk AVD for reader tests')
    commands[sys.argv[1]](target)
