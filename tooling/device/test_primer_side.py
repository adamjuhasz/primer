import subprocess
import unittest
from pathlib import Path


class SideBridge(unittest.TestCase):
    def run_session(self, events, *, owner=True, build=True, observe=False):
        script = Path(__file__).with_name("primer-side.sh").read_text()
        mocks = """
id() { echo 2000; }
getprop() {
    case "$1" in
        ro.product.device) echo r1 ;;
        ro.build.version.sdk) echo 37 ;;
        ro.haretic.version) echo haretic-20261222-1654-nightly ;;
    esac
}
pidof() { [ "$1" = system_server ] && echo 1138; }
dpm() { echo 'User 0: admin=org.primer.book/org.primer.policy.PrimerAdmin,DeviceOwner'; }
am() {
    if [ "$1" = get-current-user ]; then echo 0; else echo "$*" >&2; fi
}
timeout() {
    [ "$*" = '300 logcat -b events --pid=1138 -v threadtime,monotonic,usec -T 1 -s intercept_power:I' ] || exit 1
    cat
}
"""
        if not owner:
            mocks = mocks.replace("DeviceOwner", "ProfileOwner")
        if not build:
            mocks = mocks.replace("20261222", "20261223")
        args = ["sh", "-c", mocks + script, "primer-side"]
        if observe:
            args.append("--observe")
        result = subprocess.run(args, input=events, capture_output=True, text=True, timeout=2)
        self.assertNotEqual(result.returncode, 0)
        if observe:
            self.assertEqual(result.stderr, "")
            return result.stdout.splitlines()
        self.assertEqual(result.stdout, "")
        return result.stderr.splitlines()

    def test_physical_triple(self):
        events = """--------- beginning of events
  5239.299097  1138  1399 I intercept_power: [ACTION_DOWN,0,1]
  5239.450193  1138  1399 I intercept_power: [ACTION_UP,0,0]
  5239.533298  1138  1399 I intercept_power: [ACTION_DOWN,0,1]
  5239.641537  1138  1399 I intercept_power: [ACTION_UP,0,0]
  5239.717368  1138  1399 I intercept_power: [ACTION_DOWN,0,1]
  5239.826287  1138  1399 I intercept_power: [ACTION_UP,0,0]
"""
        stamps = ["5239299 5239450", "5239533 5239641", "5239717 5239826"]
        self.assertEqual(self.run_session(events, observe=True), ["press " + pair for pair in stamps])
        self.assertEqual(self.run_session(events), [
            "broadcast --user 0 --receiver-registered-only -p org.primer.book "
            f"-a org.primer.book.SIDE_CLICK --el down {down} --el up {up}"
            for down, up in (pair.split() for pair in stamps)
        ])
        for options in (dict(owner=False), dict(build=False)):
            self.assertEqual(self.run_session(events, **options), [])

    def test_rejected_events(self):
        down = "9.001000 1138 1399 I intercept_power: [ACTION_DOWN,0,1]\n"
        up = "9.100000 1138 1399 I intercept_power: [ACTION_UP,0,0]\n"
        for bad in ("error\n", down.replace("1138", "121"), down.replace("power", "other"),
                    down.replace(",0,1", ",1,1"), down.replace("1399", "2001")):
            self.assertEqual(self.run_session(down + bad + up), [])
        self.assertEqual(self.run_session(down + up.replace(".100", ".500")), [])
        self.assertEqual(self.run_session(up), [])
