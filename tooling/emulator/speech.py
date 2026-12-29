"""Run the synthetic decoder test on the dedicated disposable speech AVD."""
import os

from guard import Device, ROOT

if __name__ == "__main__":
    if os.getenv("SERIAL") != "emulator-5618":
        raise SystemExit("Set SERIAL=emulator-5618")
    device = Device(os.environ["SERIAL"])
    apk = ROOT / "android/speech/build/outputs/apk/androidTest/debug/speech-debug-androidTest.apk"
    if not apk.is_file():
        raise SystemExit("Build the optional speech APK first")
    install = device.run("install", "--no-incremental", "-r", "-t", str(apk), timeout=90).splitlines()
    if install not in ([b"Success"], [b"Performing Streamed Install", b"Success"]):
        raise SystemExit("Speech test install failed")
    result = device.shell("am", "instrument", "-w", "-e", "class", "org.primer.speech.DecoderTest",
                          "org.primer.speech.test/androidx.test.runner.AndroidJUnitRunner", timeout=120)
    print(result)
    if "OK (2 tests)" not in result.splitlines():
        raise SystemExit("Speech test failed")
