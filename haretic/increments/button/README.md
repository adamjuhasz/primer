# Side-button clicks and ten-second shutdown

Apply `side-click.patch` relative to pristine Haretic `frameworks/base` at
`deae936a3562542ec9cdba9b676e2d9b4d480539`. This is the second build in
the isolated services comparison. Apply it once, without the earlier
click-only experiment or the product and power patches. Only
PhoneWindowManager changes.

Use the existing `connectedLab` reader with Haretic's wheel UI disabled
and Android's awake short-press action set to do nothing. The patch leaves
these settings and the original wake and key-release paths in place.
A completed physical press of up to 350 ms requires Primer focus and an
awake, unlocked screen at both edges. A package-scoped broadcast carries
the original down and up times. The reader checks lock task and focus
again and owns the click count. A wake press does not count.

After Android's boot guard, a non-injected power down from a nonnegative
device ID arms a shutdown callback even while waking, locked, or outside
the reader. This assumes the R1 side button supplies a normal initial
power down with matching down and event times. It does not distinguish
other hardware power keys. Repeats leave the deadline unchanged. Release,
cancellation or a gesture on the same input cancels the callback. A new
press replaces the timer. Haretic's wheel help prompt and the single-key
long and very-long actions, including assistant and global actions, are
suppressed. Other gestures retain upstream handling.

At ten seconds of uptime, if still armed, system_server requests Android's
orderly shutdown without a confirmation dialog. Monkey runs are excluded.
Timing depends on delivery of key events and handler scheduling. An early
release processed before the callback cancels it even if delivery runs
late. There is no kernel or hardware override.

Run from the repository root with JDK 17.

```sh
source tooling/env.sh
python3 -m unittest haretic.tests.test_button_increment -v
```

Host tests compile the new methods and hooks with Java test doubles.
The source check applies the patch to a temporary copy of the cached,
pinned PhoneWindowManager.java. A skipped source check leaves upstream
compatibility unverified. These checks do not build or boot Android.
Physical clicks, single wake, hold timing, shutdown, lock task and
possible hardware reset before shutdown completes require device testing.
