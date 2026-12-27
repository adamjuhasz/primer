"""Check the pinned build/make patch using GNU Make and a temporary tree."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / ".local/haretic/build-make/base_system.mk"
REVISION = "90d006387398ae6899145e6531a304500cfa0f70"
DIGEST = "b06fc13b0948afec30d76a47eeaa12e1762254d50c5a223c86d71e56819ab980"
REMOVED = {
    "Shell", "com.android.adbd",
    "com.android.webview.bootstrap", "com.android.webapp", "CrossDeviceSync",
    "com.android.bettertogether", "DynamicSystemInstallationService",
    "bugreport", "bugreportz", "evemu-record", "uiautomator", "schedtest",
}
VSOCK = "service.adb.listen_addrs?=vsock:8382"
VARIABLES = ("PRODUCT_PACKAGES", "PRODUCT_HOST_PACKAGES", "PRODUCT_SYSTEM_PROPERTIES",
             "PRODUCT_SYSTEM_SERVER_APPS", "PRODUCT_PACKAGES_DEBUG")


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def evaluate(root, product, enabled):
    # Isolate direct declarations. Inherited product functions are undefined here.
    script = "include target/product/base_system.mk\nall:\n"
    for variable in VARIABLES:
        script += f"\t@echo $({variable})\n"
    args = ["make", "-rR", "-f", "-", "all", f"TARGET_PRODUCT={product}",
            "TARGET_BUILD_VARIANT=user", "LINEAGE_BUILD=true", "EMMA_INSTRUMENT=false"]
    if enabled:
        args += [f"{key}=true" for key in (
            "RELEASE_ADBD_OPEN_VSOCK_PORT", "RELEASE_USE_WEBVIEW_BOOTSTRAP_MODULE",
            "RELEASE_WEBAPP_MODULE", "RELEASE_CROSS_DEVICE_SYNC",
            "RELEASE_BETTERTOGETHER_MODULE", "RELEASE_PACKAGE_PROFILING_MODULE")]
    output = subprocess.check_output(args, cwd=root, input=script, text=True)
    return dict(zip(VARIABLES, (line.split() for line in output.splitlines()), strict=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Use pinned raw source in memory")
    args = parser.parse_args()
    if args.fetch:
        url = f"https://raw.githubusercontent.com/LineageOS/android_build/{REVISION}/target/product/base_system.mk"
        with urlopen(url, timeout=20) as response:
            data = response.read(128 * 1024)
    else:
        data = SOURCE.read_bytes()
    require(hashlib.sha256(data).hexdigest() == DIGEST, "Unexpected base_system.mk")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        path = root / "target/product/base_system.mk"
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        cases = [(product, enabled) for product in ("haretic_r1", "other", "haretic_r1_test")
                 for enabled in (False, True)]
        before = {case: evaluate(root, *case) for case in cases}
        subprocess.run(["git", "apply", str(HERE / "platform.patch")], cwd=root, check=True)
        for case in cases:
            expected = before[case]
            if case[0] == "haretic_r1":
                packages = expected["PRODUCT_PACKAGES"]
                if case[1]:
                    require("com.android.profiling" in packages, "Missing system server profiling APEX")
                    require(REMOVED <= set(packages), "Missing positive package controls")
                    require(VSOCK in expected["PRODUCT_SYSTEM_PROPERTIES"], "Missing vsock control")
                expected["PRODUCT_PACKAGES"] = [p for p in packages if p not in REMOVED]
                expected["PRODUCT_SYSTEM_PROPERTIES"] = [
                    p for p in expected["PRODUCT_SYSTEM_PROPERTIES"] if p != VSOCK]
                require({"shell_and_utilities_system", "init.usb.rc", "init.usb.configfs.rc",
                         "com.android.tethering", "NetworkStack", "wifi.rc", "audioserver",
                         "com.android.wifi", "com.android.bt", "libaaudio", "wificond_compat_symlink_module", "adbd_system_api"}
                        <= set(expected["PRODUCT_PACKAGES"]), "Missing boot dependencies")
            require(evaluate(root, *case) == expected, f"Unexpected direct selections: {case}")
    print("PASS_HOST: six isolated base_system.mk product configurations")


if __name__ == "__main__":
    main()
