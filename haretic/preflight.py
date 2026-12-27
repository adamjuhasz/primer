"""Read-only checks on an authorized Linux source tree. Never sync or provision."""
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

BUNDLE = Path(__file__).resolve().parent
PATCHES = {'prebuilts/misc': ['protobuf.patch'],
           'device/rabbit/r1': ['device.patch'], 'build/make': ['platform.patch'],
           'frameworks/base': ['framework/primer.patch', 'immersive/primer-immersive.patch',
                               'power/primer-power.patch', 'watchdog/heartbeat.patch']}
WATCHDOG = ('PrimerWatchdog.java', 'RebootGuard.java')


DEVICE = 'device/rabbit/r1'
MODULES = (
    'crc8.ko', 'pvrsrvkm.ko', 'mtk_btif_drv.ko', 'wmt_drv.ko', 'wmt_chrdev_wifi.ko',
    'wlan_drv_gen4m.ko', 'btmtk_wmt.ko', 'snd-soc-aw87390.ko', 'snd-soc-aw88395-lib.ko',
)
CONSYS = (
    'WMT_SOC.cfg', 'soc1_0_patch_mcu_1_1_hdr.bin', 'soc1_0_ram_mcu_1_1_hdr.bin',
    'soc1_0_ram_bt_1_1_hdr.bin', 'soc1_0_ram_wifi_1_1_hdr.bin', 'WIFI_RAM_CODE_soc1_0_1_1.bin',
)
# Pinned media/media.mk PRODUCT_COPY_FILES, including the relocated 32-bit libraries.
MEDIA = (
    'etc/mtk_platform_codecs_config.xml',
    'etc/seccomp_policy/android.hardware.media.c2@1.2-mediatek-seccomp-policy',
    'bin/hw/android.hardware.media.c2@1.2-mediatek',
    'lib/r1-c2/android.hardware.media.c2@1.0.so',
    'lib/r1-c2/android.hardware.media.c2@1.1.so',
    'lib/r1-c2/android.hardware.media.c2@1.2.so',
    'lib/hw/android.hardware.graphics.mapper@4.0-impl-mediatek.so',
    'lib/hw/gralloc.rogue.so',
    'lib/libHEVCdec_sa.ca7.android.so',
    'lib/libPVRMtkutils.so',
    'lib/r1-c2/libavservices_minijail_vendor.so',
    'lib/libbwc.so',
    'lib/r1-c2/libcodec2_hidl@1.0.so',
    'lib/r1-c2/libcodec2_hidl@1.1.so',
    'lib/r1-c2/libcodec2_hidl@1.2.so',
    'lib/r1-c2/libcodec2_hidl_plugin.so',
    'lib/libcodec2_mtk_c2store.so',
    'lib/libcodec2_mtk_vdec.so',
    'lib/libcodec2_mtk_venc.so',
    'lib/r1-c2/libcodec2_soft_common.so',
    'lib/r1-c2/libcodec2_vndk.so',
    'lib/libcodec2_vpp_qt_plugin.so',
    'lib/libcodec2_vpp_rs_plugin.so',
    'lib/libformatter.so',
    'lib/libged.so',
    'lib/libgpud.so',
    'lib/libgralloc_extra.so',
    'lib/libgralloc_metadata.so',
    'lib/libh264dec_customize.so',
    'lib/libh264dec_sa.ca7.so',
    'lib/libh264dec_sd.ca7.so',
    'lib/libh264dec_se.ca7.so',
    'lib/libh264enc_sa.ca7.so',
    'lib/r1-c2/libhwbinder.so',
    'lib/libion_mtk.so',
    'lib/libion_ulit.so',
    'lib/libmp4enc_sa.ca7.so',
    'lib/libmtk_drvb.so',
    'lib/libmtkperf_client_vendor.so',
    'lib/libpowerhalwrap_vendor.so',
    'lib/r1-c2/libsfplugin_ccodec_utils.so',
    'lib/libmpvr.so',
    'lib/libsrv_um.so',
    'lib/r1-c2/libstagefright_bufferpool@2.0.1.so',
    'lib/libthha.so',
    'lib/libvcodec_oal.so',
    'lib/libvcodec_utility.so',
    'lib/libvcodecdrv.so',
    'lib/libvp8dec_sa.ca7.so',
    'lib/libvp9dec_sa.ca7.so',
)
COPIED_FILES = (
    'media/shim/Android.bp', 'media/dpframework/Android.bp',
    'audio/ucm2/conf.d/mt6765-mt6357/rabbit-r1.conf',
    'audio/ucm2/Rabbit/r1/HiFi.conf',
    'audio/init.r1.audio.rc',
    'audio/init.r1.audio-restart.rc',
    'camera/camera_hal.yaml',
    'camera/configuration.yaml',
    'camera/hi846.yaml',
    'camera/init.r1.camera.rc',
    'frameworks/native/data/etc/android.hardware.camera.xml',
    'frameworks/native/data/etc/android.hardware.camera.front.xml',
    'connectivity/init.mtk-consys.rc',
    'connectivity/init.mtk-consys.wifi-on.rc',
    'connectivity/mtk-consys-wifi-on.sh',
    'frameworks/native/data/etc/android.hardware.bluetooth_le.xml',
    'media/seccomp_policy/android.hardware.media.c2@1.2-extended-seccomp-policy',
    'media/init.r1.media.rc',
    'media/ueventd.r1-media.rc',
    'media/media_profiles_V1_0.xml',
    'media/media_codecs_c2.xml',
)
REQUIRED_INPUTS = (
    'prebuilts/vndk/v31/arm/arch-arm-armv7-a-neon/shared/vndk-core/libstagefright_foundation.so',
    'device/rabbit/r1/prebuilt/Image.gz', 'device/rabbit/r1/prebuilt/dtb/table.dtb',
    'device/rabbit/r1/prebuilt/dtbo.img', 'device/rabbit/r1/prebuilt/health-prebuilt.mk',
    'device/rabbit/r1/prebuilt/firmware/aw87390_acf.bin',
    'vendor/rabbit/r1-pvr/r1-pvr.mk', 'vendor/rabbit/r1-pvr/BoardConfigPvr.mk',
    *(f'{DEVICE}/prebuilt/{name}' for name in MODULES),
    *(f'vendor/rabbit/r1-consys/proprietary/firmware/{name}' for name in CONSYS),
    *(f'vendor/rabbit/r1-media/proprietary/{name}' for name in MEDIA),
    *(name if name.startswith('frameworks/') else f'{DEVICE}/{name}' for name in COPIED_FILES),
)


def inspect_inputs(root):
    for name in REQUIRED_INPUTS:
        path = root / name
        if not path.is_file() or not path.stat().st_size:
            yield f'Missing device input {name}'
    if not any(path.is_file() and path.stat().st_size
               for path in (root / 'hardware/mediatek').rglob('Android.bp')):
        yield 'Missing MediaTek source hardware/mediatek for 32-bit Codec2 dependencies'


def git(path, *args):
    return subprocess.run(['git', '--no-optional-locks', '-C', path, *args],
                          capture_output=True, text=True)


def inspect_release(root, inventory=BUNDLE/'release-inputs.sha256'):
    # Device prebuilts are ignored by git. Check their contents independently.
    seen = set()
    for line in inventory.read_text().splitlines():
        digest, _, name = line.partition('  ')
        path = root/name
        if (not name.startswith(('vendor/rabbit/', DEVICE+'/prebuilt/'))
                or '..' in Path(name).parts or name in seen):
            yield 'Invalid release input inventory'
            return
        seen.add(name)
        if (not path.is_file() or path.resolve() != path or not 0 < path.stat().st_size <= 96 << 20):
            yield f'Invalid release input {name}'
            continue
        sha = hashlib.sha256()
        with path.open('rb') as source:
            for block in iter(lambda: source.read(1 << 20), b''):
                sha.update(block)
        if sha.hexdigest() != digest:
            yield f'Unexpected release input {name}'
    if len(seen) != 114:
        yield 'Incomplete release input inventory'


def inspect(root):
    sources = json.loads((BUNDLE/'sources.json').read_text())
    if (platform.system(), platform.machine()) != ('Linux','x86_64'):
        yield 'Need an x86-64 Linux builder'
    projects = {'.repo/manifests': sources['manifest'], **sources['projects'], **sources['excluded']}
    for name, pin in projects.items():
        path = root/name
        head = git(path, 'rev-parse', 'HEAD')
        if head.returncode or head.stdout.strip() != pin['revision']:
            yield f"Missing or different checkout {name} at {pin['revision']}"
            continue
        if name in PATCHES:
            status = git(path, 'status', '--porcelain', '--untracked-files=normal')
            if status.returncode or status.stdout.strip():
                yield f'Need clean source {name}'
            for patch in PATCHES[name]:
                result = git(path, 'apply', '--check', '--whitespace=error', BUNDLE/patch)
                if result.returncode:
                    yield f'Patch conflict {patch}'
    for name in WATCHDOG:
        path = root/'frameworks/base'/sources['frameworkFiles']['directory']/name
        if path.exists() or path.is_symlink():
            yield f'Refusing to overwrite existing framework source {name}'
    yield from inspect_inputs(root)
    yield from inspect_release(root)
    if (root/'device/rabbit/r1/primer/PrimerBook.apk').exists():
        yield 'Refusing to overwrite existing book'


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python3 preflight.py ANDROID_ROOT')
    blockers = list(inspect(Path(sys.argv[1]).resolve()))
    if blockers:
        print('\n'.join(blockers))
        raise SystemExit(1)
    print('Pinned projects, patch contexts and required input paths present. Provenance and boot unverified.')
