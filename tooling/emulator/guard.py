"""Only private, disposable Primer AVDs. No arbitrary command-line passthrough."""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / '.local'
SDK = LOCAL / 'sdk'
AVDS = LOCAL / 'android/avd'
ADB = SDK / 'platform-tools/adb'
READER_PROFILES = {'emulator-5570': 33, 'emulator-5574': 36}
KIOSK_SUFFIXES = {
    'emulator-5572': '', 'emulator-5576': '-kiosk', 'emulator-5578': '-lab',
    'emulator-5580': '-fault', 'emulator-5582': '-recovery',
    'emulator-5584': '-validation', 'emulator-5586': '-validation2',
}
FAULT_PROFILES = ('emulator-5580', 'emulator-5582', 'emulator-5584', 'emulator-5586')
API36_HOME = {'emulator-5592': '-haretic-lab3', 'emulator-5594': '-haretic-lab4',
                'emulator-5596': '-haretic-lab5'}
API36_LABS = {'emulator-5588': '-haretic-lab', 'emulator-5590': '-haretic-lab2', **API36_HOME}
STOCK_FIXTURE = 'emulator-5616'
API37_LABS = {STOCK_FIXTURE: '-stock-swipe', 'emulator-5598': '-release-control',
              'emulator-5602': '-stock-watchdog', 'emulator-5618': '-speech'}
HARETIC_LABS = {**API36_HOME, **API37_LABS}
CONNECTED_FIXTURES = {'emulator-5608': '-connected-os-fixture', 'emulator-5610': '-fox-opening',
                      'emulator-5612': '-fox-spread', 'emulator-5614': '-swipe', 'emulator-5620': '-window'}
CONNECTED_OS = {'emulator-5606': '-connected-os', **CONNECTED_FIXTURES}
API37_LABS.update(CONNECTED_OS)
KIOSK_SUFFIXES.update(API37_LABS)
KIOSK_SUFFIXES.update(API36_LABS)
PROFILES = {**READER_PROFILES, **dict.fromkeys(KIOSK_SUFFIXES, 34), **dict.fromkeys(API36_LABS, 36),
            **dict.fromkeys(API37_LABS, 37)}


def inventory(raw):
    rows = [s.split() for s in raw.splitlines() if s.strip()]
    if not rows or rows[0] != 'List of devices attached'.split():
        raise RuntimeError('Unexpected adb inventory')
    return rows[1:]


def verify(rows, serial):
    if serial not in PROFILES or len(rows) != 1 or rows[0][:2] != [serial, 'device']:
        raise RuntimeError('Need exactly the explicitly selected online Primer emulator')
    if any(p.startswith('usb:') for p in rows[0]):
        raise RuntimeError('USB target rejected')
    transports = [p[13:] for p in rows[0] if p.startswith('transport_id:')]
    if len(transports) != 1 or not transports[0].isdecimal():
        raise RuntimeError('Missing unique transport')
    return transports[0]


class Device:
    def __init__(self, serial):
        if serial not in PROFILES:
            raise RuntimeError('Specify one Primer SERIAL from ' + ', '.join(PROFILES))
        self.serial = serial
        self.api = PROFILES[serial]
        self.name = f'primer-r1-api{self.api}' + KIOSK_SUFFIXES.get(serial, '')
        self.path = AVDS / (self.name + '.avd')
        self.marker = self.path / 'primer-disposable'
        if any(os.getenv(k) for k in ('ADB_SERVER_SOCKET','ANDROID_ADB_SERVER_ADDRESS','ANDROID_ADB_SERVER_PORT','ANDROID_SERIAL')):
            raise RuntimeError('Remove adb endpoint/target overrides first')

    def raw(self, *args, timeout=20, data=None):
        return subprocess.run([ADB, *args], check=True, stdout=subprocess.PIPE,
                              timeout=timeout, input=data).stdout

    def devices(self):
        return inventory(self.raw('devices', '-l').decode())

    def profile_files(self):
        descriptor = AVDS / (self.name + '.ini')
        for entry in (self.path, self.path / 'config.ini', descriptor):
            if entry.resolve(strict=True) != entry:
                raise RuntimeError('Symlinks are not allowed in disposable AVD identity')
        paths = [s.split('=',1)[1].strip() for s in descriptor.read_text().splitlines()
                 if s.partition('=')[0].strip() == 'path' and '=' in s]
        if paths != [str(self.path)]:
            raise RuntimeError('Wrong AVD path')

    def local_profile(self):
        self.profile_files()
        if self.marker.resolve(strict=True) != self.marker or self.marker.read_text() != self.serial:
            raise RuntimeError('Not a marked local disposable AVD')

    def prepare_android17(self):
        # Tools 19 parse the decimal API as zero, disabling hardware acceleration.
        if self.serial not in API37_LABS:
            raise RuntimeError('Expected Android 17 release control')
        self.local_profile()
        cfg = (self.path / 'config.ini').read_text().splitlines()
        images = [tuple(part.strip() for part in line.split('=', 1))
                  for line in cfg if line.strip().startswith('image.sysdir.')]
        if images != [('image.sysdir.1', 'system-images/android-37.0/default/arm64-v8a/')]:
            raise RuntimeError('Unexpected API 37 system image')
        descriptor = AVDS / (self.name + '.ini')
        lines = descriptor.read_text().splitlines(keepends=True)
        targets = [line.strip() for line in lines if line.partition('=')[0].strip() == 'target']
        if targets == ['target=android-0']:
            descriptor.write_text(''.join(line.replace('target=android-0', 'target=android-37')
                                          if line.strip() == targets[0] else line for line in lines))
        elif targets != ['target=android-37']:
            raise RuntimeError('Unexpected API 37 AVD descriptor')

    def guard(self):
        self.local_profile()
        transport = verify(self.devices(), self.serial)
        if self.raw('-s', self.serial, 'emu', 'avd', 'name').decode().splitlines() != [self.name, 'OK']:
            raise RuntimeError('Wrong emulator name')
        if self.raw('-t', transport, 'shell', 'getprop', 'ro.kernel.qemu').strip() != b'1':
            raise RuntimeError('No QEMU identity')
        if verify(self.devices(), self.serial) != transport:
            raise RuntimeError('Transport changed')
        return transport

    def run(self, *args, **kw):
        # Pin the verified connection, including across USB hotplug.
        return self.raw('-t', self.guard(), *args, **kw)

    def shell(self, *args, **kw):
        return self.run('shell', *args, **kw).decode().strip()

    def stop(self):
        self.shell('sync')
        if b'OK' not in self.run('emu', 'kill'):
            raise RuntimeError('Emulator stop failed')
        for _ in range(30):
            time.sleep(1)
            if not self.devices() and not (self.path/'hardware-qemu.ini.lock').exists():
                return
        raise TimeoutError('Emulator did not release its AVD')

    def boot(self):
        if self.devices():
            raise RuntimeError('Boot requires an empty adb inventory')
        if os.environ.get('ANDROID_AVD_HOME') != str(AVDS):
            raise RuntimeError('Source project environment')
        if not self.path.exists():
            if self.path.is_symlink() or os.path.lexists(AVDS / (self.name+'.ini')):
                raise RuntimeError('Unrecognized AVD descriptor')
            image_api = '37.0' if self.serial in API37_LABS else str(self.api)
            subprocess.run(['avdmanager','create','avd','-n',self.name,'-k',
                            f'system-images;android-{image_api};default;arm64-v8a'],
                           input=b'no\n', check=True,timeout=90)
            self.profile_files()
            cfg = self.path / 'config.ini'
            settings = dict(line.split('=',1) for line in cfg.read_text().splitlines() if '=' in line)
            clean = {k.strip():v.strip() for k,v in settings.items()}
            clean.update({'hw.lcd.width':'480','hw.lcd.height':'640','hw.lcd.density': '186' if self.serial in API36_LABS or self.serial in API37_LABS else '240',
                          'hw.keyboard':'yes','hw.ramSize':'2048','hw.initialOrientation':'portrait',
                          'hw.camera.back':'none','hw.camera.front':'none','skin.dynamic':'yes',
                          'skin.name':'480x640','skin.path':'480x640','showDeviceFrame':'no',
                          'disk.dataPartition.size':'2G','hw.gpu.enabled':'yes'})
            cfg.write_text(''.join(f'{k}={v}\n' for k,v in clean.items()))
            with self.marker.open('x') as marker:
                marker.write(self.serial)
        if self.serial in API37_LABS:
            self.prepare_android17()
        else:
            self.local_profile()
        args = ['emulator','-avd',self.name,'-port',self.serial.split('-')[1],
                '-no-snapshot','-no-boot-anim','-no-audio','-gpu','auto','-no-metrics']
        if os.getenv('HEADLESS') == 'yes':
            args.append('-no-window')
        with (LOCAL/'logs'/self.name).open('ab') as out:
            proc = subprocess.Popen(args, stdout=out, stderr=out, stdin=subprocess.DEVNULL,
                                    start_new_session=True)
        for _ in range(150):
            time.sleep(1)
            if proc.poll() is not None:
                raise RuntimeError('Emulator quit, inspect .local/logs/'+self.name)
            rows = self.devices()
            if not rows or (len(rows)==1 and rows[0][:2] == [self.serial,'offline']):
                continue  # no commands until fully online
            verify(rows,self.serial)
            if self.shell('getprop','sys.boot_completed') == '1':
                print(self.name,self.serial,self.shell('wm','size'),self.shell('wm','density'))
                return
        raise TimeoutError('Boot timeout')


if __name__ == '__main__':
    device = Device(os.getenv('SERIAL'))
    if sys.argv[1:] == ['start']:
        device.boot()
    elif sys.argv[1:] == ['stop']:
        device.stop()
    else:
        sys.exit('Choose start or stop')
