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
inherit-product = $(eval parents += $(1))
include device/rabbit/r1/haretic_r1.mk
include device/rabbit/r1/device.mk
include device/rabbit/r1/charging/product.mk
include build/make/target/product/base_system.mk
all:
	@echo $(PRODUCT_PACKAGES)
	@echo $(parents)
	@echo $(TARGET_HEALTH_HAL) $(TARGET_THERMAL_HAL) $(TARGET_SUPPORTS_SUSPEND) $(TARGET_POWER_HAL)
	@echo $(TARGET_HOSTAPD_AND_WPA_SUPPLICANT_FORM) $(TARGET_BLUETOOTH_HAL) $(TARGET_SENSORS_HAL) $(TARGET_CAMERA_PROVIDER_HAL)
"""


class Product(unittest.TestCase):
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
        packages, parents, health, peripherals = result.stdout.splitlines()
        self.assertEqual(health, 'r1 linaro-libpm true perfmgr-lineage')
        self.assertEqual(peripherals, 'none none none none')
        apps = set(packages.split())
        required = {'PrimerBook', 'SystemUI', 'FrameworksResR1', 'SystemUIR1', 'LineageSdkR1',
                    'android.hardware.boot-service.r1', 'android.hardware.health-service.r1',
                    'r1-charging', 'r1-health-initial-ready', 'ManagedProvisioning', 'SettingsProvider'}
        self.assertFalse(required - apps, required - apps)
        blocked = {'Settings','Launcher3QuickStep','OpenCamera','Cromite','AuroraStore','r1-wheeld',
                   'haretic-magisk-apk','Shell','com.android.adbd','R1Wheel','R1Performance','r1-expdb',
                   'DroidIfy','r1-selftest.sh','Trebuchet','Updater','HTMLViewer','DeviceAsWebcam',
                   'R1WebDesk','sshd','cameraserver','webview','Provision'}
        self.assertFalse(blocked & apps, blocked & apps)
        self.assertIn('device/rabbit/r1/charging/product.mk', parents.split())
        self.assertNotRegex(parents, 'full_base|common_full|camera/|connectivity/|modem/|gnss/|audio/')

    def test_variant_and_options(self):
        for variant in ('eng', 'userdebug', ''):
            self.assertIn('Primer requires', self.evaluate(variant=variant).stderr)
        for name in ('WITH_GMS','WITH_ADB_INSECURE','TARGET_INITIAL_BRINGUP','TARGET_CONSOLE_AS_ROOT','PRODUCT_IS_GO'):
            self.assertIn('Unsupported Primer', self.evaluate(option=name+'=true').stderr)

    def test_health_guard(self):
        self.assertNotEqual(self.evaluate(health=None).returncode, 0)
        self.assertIn('Reinstall', self.evaluate(health='lineage_r1').stderr)
        self.assertIn('CONFIG_BATTERY', self.evaluate(soc='n').stderr)

    def test_board_and_power(self):
        board = (DEVICE/'BoardConfig.mk').read_text()
        self.assertIn('BOARD_AVB_ENABLE := true', board)
        self.assertIn('TARGET_NO_BOOTLOADER := true', board)
        self.assertNotIn('--flags', board)
        self.assertNotIn('permissive', board)
        self.assertNotIn('vendor.prop', board)
        actions = ET.parse(DEVICE/'overlay/FrameworksResR1/res/values/config.xml')
        self.assertEqual([x.text for x in actions.findall("./string-array[@name='config_globalActionsList']/item")],
                         ['power','emergency'])
        features = ET.parse(DEVICE/'permissions/r1-hardware.xml')
        excluded = {x.get('name') for x in features.findall('unavailable-feature')}
        self.assertTrue({'android.hardware.'+k for k in ['camera','camera.any','wifi','microphone','bluetooth']} <= excluded)
        self.assertNotIn('privileged:', (DEVICE/'primer/Android.bp').read_text())


if __name__ == '__main__':
    unittest.main()
