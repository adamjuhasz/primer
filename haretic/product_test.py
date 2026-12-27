"""Evaluate direct Make declarations and exercise the real Haretic Health guard.
This harness runs only against the throwaway staging tree. It cannot resolve Soong dependencies.
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(sys.argv.pop())
DEVICE = ROOT / 'device/rabbit/r1'
SCRIPT = """
SRC_TARGET_DIR := build/make/target
TARGET_COPY_OUT_PRODUCT := product
inherit-product = $(eval parents += $(1))
include device/rabbit/r1/haretic_r1.mk
include device/rabbit/r1/device.mk
include device/rabbit/r1/charging/product.mk
include device/rabbit/r1/connectivity/connectivity.mk
include device/rabbit/r1/audio/audio.mk
include device/rabbit/r1/camera/camera.mk
include device/rabbit/r1/media/media.mk
include build/make/target/product/base_system.mk
all:
	@echo $(PRODUCT_PACKAGES)
	@echo $(parents)
	@echo $(TARGET_HEALTH_HAL) $(TARGET_THERMAL_HAL) $(TARGET_SUPPORTS_SUSPEND) $(TARGET_POWER_HAL)
	@echo $(TARGET_HOSTAPD_AND_WPA_SUPPLICANT_FORM) $(TARGET_BLUETOOTH_HAL) $(TARGET_SENSORS_HAL) $(TARGET_AUDIO_HAL)
	@echo $(filter ro.product.bootanim.file=%,$(PRODUCT_PRODUCT_PROPERTIES))
	@echo $(foreach pair,$(PRODUCT_COPY_FILES),$(if $(findstring :product/media/,$(pair)),$(pair)))
"""


class Product(unittest.TestCase):
    def test_omitted_components(self):
        selection = (DEVICE / 'haretic_r1.mk').read_text().splitlines()
        skipped = next(line for line in selection if line.startswith('PRODUCT_SOURCE_ROOT_DIRS +='))
        for subtree in ('device/rabbit/r1/apps', 'device/rabbit/r1/tunnels', 'prebuilts/misc/protobuf_vendorcompat'):
            self.assertIn('-' + subtree, skipped.split())
        service = ROOT / 'frameworks/base/services/core'
        self.assertNotIn('LMOFaceServer', (service / 'Android.bp').read_text())
        server = service / 'java/com/android/server'
        self.assertFalse((server / 'libremobileos/FaceUnlockHelper.java').exists())
        face = server / 'biometrics/sensors/face'
        self.assertIn('super.registerAuthenticators_enforcePermission();',
                      (face / 'FaceService.java').read_text())
        self.assertIn('FaceSensorConfigurations::getIFace',
                      (face / 'aidl/FaceProvider.java').read_text())
        self.assertNotIn('FaceUnlockHelper', (face / 'aidl/Sensor.java').read_text())

    def test_lunch_choice(self):
        self.assertEqual((DEVICE / 'AndroidProducts.mk').read_text().splitlines()[-1],
                         'COMMON_LUNCH_CHOICES := haretic_r1-cp2a-user')

    def evaluate(self, variant='user', product='haretic_r1', health='haretic_r1', soc='y', option=''):
        # Stand-in selectors exist only in a separate test include path. Never ship them.
        with tempfile.TemporaryDirectory() as temp:
            if health:
                stub = Path(temp)/'device/rabbit/r1/prebuilt/health-prebuilt.mk'
                stub.parent.mkdir(parents=True)
                stub.write_text(f'R1_INSTALLED_HEALTH_PRODUCT := {health}\nR1_PREBUILT_SOC_CONFIG := {soc}\n')
            return subprocess.run(['make','-rR','-I',temp,'-f','-','all',
                'TARGET_PRODUCT='+product, 'TARGET_BUILD_VARIANT='+variant] + ([option] if option else []),
                cwd=ROOT, text=True, input=SCRIPT, capture_output=True)

    def test_direct_selections(self):
        result = self.evaluate()
        self.assertEqual(result.returncode, 0, result.stderr)
        packages, parents, health, peripherals, selector, media = result.stdout.splitlines()
        self.assertEqual(selector, 'ro.product.bootanim.file=primer.zip')
        # Lineage defines both default animation targets even on this minimal product.
        self.assertCountEqual(media.split(), [
            'device/rabbit/r1/primer/bootanimation.zip:product/media/primer.zip',
            'device/rabbit/r1/primer/bootanimation.zip:product/media/userspace-reboot.zip',
            'device/rabbit/r1/primer/shutdownanimation.zip:product/media/shutdownanimation.zip'])
        self.assertEqual(health, 'r1 linaro-libpm true perfmgr-lineage')
        self.assertEqual(peripherals, 'apex-mainline_common default-aidl mainline mainline')
        apps = set(packages.split())
        required = {'PrimerBook', 'SystemUI', 'FrameworksResR1', 'SystemUIR1', 'LineageSdkR1',
                    'android.hardware.boot-service.r1', 'android.hardware.health-service.r1',
                    'r1-charging', 'r1-health-initial-ready', 'ManagedProvisioning', 'SettingsProvider',
                    'android.hardware.camera.provider-service.lineage', 'camera.libcamera', 'cameraserver',
                    'WifiResR1', 'WifiNoSaeUpgradeR1', 'libwifi-hal-r1', 'android.hardware.wifi-service', 'r1-wifi-nvram', 'r1-bt-bdaddr',
                    'com.android.bt', 'com.android.wifi', 'audioserver', 'libaaudio', 'wifi.rc', 'NetworkStack'}
        self.assertFalse(required - apps, required - apps)
        blocked = {'Settings','Launcher3QuickStep','OpenCamera','Cromite','AuroraStore','r1-wheeld',
                   'haretic-magisk-apk','Shell','com.android.adbd','R1Wheel','R1Performance','r1-expdb',
                   'DroidIfy','r1-selftest.sh','Trebuchet','Updater','HTMLViewer','DeviceAsWebcam',
                   'R1WebDesk','sshd','webview','Provision'}
        self.assertFalse(blocked & apps, blocked & apps)
        for part in ['charging/product', 'audio/audio', 'camera/camera', 'connectivity/connectivity', 'media/media']:
            self.assertIn(f'device/rabbit/r1/{part}.mk', parents.split())
        self.assertNotRegex(parents, 'full_base|common_full|modem/|gnss/')

    def test_variant_and_options(self):
        for variant in ('eng', 'userdebug', ''):
            self.assertIn('Primer requires', self.evaluate(variant=variant).stderr)
        for name in ('WITH_GMS','WITH_ADB_INSECURE','TARGET_INITIAL_BRINGUP','TARGET_CONSOLE_AS_ROOT','PRODUCT_IS_GO'):
            self.assertIn('Unsupported Primer', self.evaluate(option=name+'=true').stderr)

    def test_health_guard(self):
        self.assertNotEqual(self.evaluate(health=None).returncode, 0)
        self.assertIn('Reinstall', self.evaluate(health='lineage_r1').stderr)
        self.assertIn('CONFIG_BATTERY', self.evaluate(soc='n').stderr)

    def test_modules(self):
        # Isolate BoardConfig from missing vendor trees while exercising its actual
        # assignments after common has added every available module.
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('device/mainline/common/BoardConfigMainlineCommon.mk',
                         'vendor/rabbit/r1-pvr/BoardConfigPvr.mk'):
                stub = Path(tmp)/name
                stub.parent.mkdir(parents=True, exist_ok=True)
                stub.write_text('BOARD_VENDOR_KERNEL_MODULES += x/wlan_drv_gen4m.ko x/r1-md-probe.ko x/btmtk_wmt.ko\n'
                                if name.startswith('device/') else '')
            output = subprocess.check_output(
                ['make', '-rR', '-I', tmp, '-f', '-', 'all', 'R1_GPU=pvr', 'TARGET_PRODUCT=haretic_r1'],
                cwd=ROOT, text=True, input='include device/rabbit/r1/BoardConfig.mk\n'
                'all:\n\t@echo $(BOARD_VENDOR_KERNEL_MODULES)\n')
            self.assertEqual(set(output.split()), {'x/wlan_drv_gen4m.ko', 'x/btmtk_wmt.ko'})

    def test_board_and_power(self):
        board = (DEVICE/'BoardConfig.mk').read_text()
        self.assertIn('BOARD_AVB_ENABLE := true', board)
        self.assertIn('TARGET_NO_BOOTLOADER := true', board)
        self.assertNotIn('--flags', board)
        self.assertNotIn('permissive', board)
        self.assertIn('vendor.prop', board)
        actions = ET.parse(DEVICE/'overlay/FrameworksResR1/res/values/config.xml')
        self.assertEqual([x.text for x in actions.findall("./string-array[@name='config_globalActionsList']/item")],
                         ['power','emergency'])
        features = ET.parse(DEVICE/'permissions/r1-hardware.xml')
        excluded = {x.get('name') for x in features.findall('unavailable-feature')}
        self.assertFalse({'android.hardware.'+k for k in ['camera','camera.any','wifi','microphone','bluetooth']} & excluded)
        self.assertNotIn('privileged:', (DEVICE/'primer/Android.bp').read_text())


if __name__ == '__main__':
    unittest.main()
