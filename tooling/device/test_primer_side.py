import subprocess
import tempfile
import unittest
from pathlib import Path


class SideBridge(unittest.TestCase):
    def run_session(self, events, *, owner=True, build=True, duplicate=False):
        script = Path(__file__).with_name("primer-side.sh").read_text()
        with tempfile.TemporaryDirectory() as root:
            for event in ("event1", "event2"):
                path = Path(root, event, "device")
                path.mkdir(parents=True)
                name = "mtk-pmic-keys" if event == "event2" or duplicate else "wheel"
                (path / "name").write_text(name + "\n")
            script = script.replace("/sys/class/input", root).replace('[ -c "$node" ]', ':')
            mocks = """
id() { echo 2000; }
getprop() {
    case "$1" in
        ro.product.device) echo r1 ;;
        ro.build.version.sdk) echo 37 ;;
        ro.haretic.version) echo haretic-20261222-1654-nightly ;;
    esac
}
dpm() { echo 'User 0: admin=org.primer.book/org.primer.policy.PrimerAdmin,DeviceOwner'; }
am() {
    if [ "$1" = get-current-user ]; then echo 0; else echo "$*" >&2; fi
}
timeout() {
    [ "$*" = '300 getevent -qt /dev/input/event2' ] || exit 1
    cat
}
"""
            if not owner:
                mocks = mocks.replace("DeviceOwner", "ProfileOwner")
            if not build:
                mocks = mocks.replace("20261222", "20261223")
            result = subprocess.run(["sh", "-c", mocks + script], input=events,
                                    capture_output=True, text=True, timeout=2)
            self.assertNotEqual(result.returncode, 0)  # EOF terminates the helper.
            self.assertEqual(result.stdout, "")
            return result.stderr.splitlines()

    def test_short_press(self):
        events = """[       9.008999] 0001 0074 00000001
[       9.009000] 0000 0000 00000000
[       9.020000] 0001 0073 00000000
[       9.123456] 0001 0074 00000000
"""
        self.assertEqual(self.run_session(events), [
            "broadcast --user 0 --receiver-registered-only -p org.primer.book "
            "-a org.primer.book.SIDE_CLICK --el down 9008 --el up 9123"
        ])
        for options in (dict(owner=False), dict(build=False), dict(duplicate=True)):
            self.assertEqual(self.run_session(events, **options), [])

    def test_rejected_events(self):
        down = "[12345678.001000] 0001 0074 00000001\n"
        up = "[12345678.100000] 0001 0074 00000000\n"
        for middle in ("Can't enable monotonic clock reporting\n",
                       "[12345678.012000] 0000 0003 00000000\n",
                       "[12345678.012000] 0001 0074 00000002\n", down):
            self.assertEqual(self.run_session(down + middle + up), [])
        self.assertEqual(self.run_session(down + up.replace(".100", ".500")), [])
        self.assertEqual(self.run_session(up), [])
