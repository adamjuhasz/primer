import os
import re
import struct
import sys
import time
from pathlib import Path
from guard import Device, ROOT, LOCAL

PKG = 'org.primer.book'
ACTIVITY = PKG+'/.BookActivity'
APK = ROOT/'android/app/build/outputs/apk'
PACK = ROOT/'fixtures/packs/demo.primer'
OUT = LOCAL/'evidence'
OUT.mkdir(exist_ok=True)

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
    for file in ['debug/app-debug.apk']+(['androidTest/debug/app-debug-androidTest.apk'] if tests else []):
        result = d.run('install','-r','-t',str(APK/file),timeout=60)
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
        if states and states[-1][0] == expected:
            print(d.name,states[-1],'host elapsed',round(time.monotonic()-start,3),flush=True)
            return states[-1]
        if states and states[-1][0] in ('FALLBACK','END') and states[-1][0] != expected:
            break
        time.sleep(.2)
    raise RuntimeError(log[-2400:])

def demo(d):
    install(d)
    restart(d)
    stage(d,PACK.read_bytes())
    mode, index, count = launch(d)
    require(count=='100', 'Wrong collection')
    time.sleep(.4)
    shot(d,'demo')
    print(trace(d)[-800:])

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
    shot(d,'start')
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
    import json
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


if __name__=='__main__':
    target=Device(os.getenv('SERIAL'))
    {'demo':demo,'test-emulator':exercise,'bench-emulator':bench}[sys.argv[1]](target)
