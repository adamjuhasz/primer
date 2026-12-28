# Stage 3 system watchdog

HOST experiment for the two-process connectedLab APK on the isolated button
baseline. The source inputs are relative to the PrimerOS repository root.

1. On Haretic frameworks/base at `deae936a3562542ec9cdba9b676e2d9b4d480539`
   with the isolated button increment, apply `haretic/watchdog/heartbeat.patch`
   relative to frameworks/base. This adds the ATM initialization and refresh
   hooks for resume, sleep, wake and owner changes.
2. Add exactly `haretic/watchdog/RebootGuard.java` and
   `haretic/increments/watchdog/PrimerWatchdog.java` under
   `services/core/java/com/android/server/wm/`. Exclude all test classes.
   The older `haretic/watchdog/PrimerWatchdog.java` assumes a single HOME
   activity and calls killApplicationSync on the whole package. That would
   also remove the process responsible for connectedLab recovery.
3. Rebuild services against the exact baseline and inspect the output before
   considering any device work. The existing two-way services comparison
   deliberately excludes watchdog changes.

## Recovery sequence

The APK's HeartbeatService checks the private reader after 12 seconds and
allows another 4 seconds for reader self-recovery. HomeActivity limits fresh
launches to three per minute. Android handles process death. A responsive
fallback HOME during this cooldown is allowed. Missing processes, rapid
crash loops and system dialogs are insufficient evidence for a reboot.

The system fallback sends a main-thread ping after 30 seconds, repeats it
after 30 seconds of silence and requires another 30 seconds of silence on
the same focused activity and application thread. Either reply cancels
escalation. Only the device owner's locked HomeActivity task on the default
display qualifies, with HomeActivity or BookActivity on top. The current
user must be unlocked. Sleep, keyguard, loss of focus, a changed thread or
leaving dedicated lock task invalidates the target at the next check.
LauncherExit stops lock task before launching Launcher3. There is no attempt
to reclaim HOME, kill a package, change policy or wake the screen.

A durable exclusive marker in the system data directory must succeed before
the worker rechecks interactivity and eligibility and calls PowerManager.
A late cancellation can consume the reservation. A denied or failed reboot
keeps it. Only ten minutes of responsive reader pings can clear the marker.
A stalled target with an existing reservation receives no further pings
after its second missed reply until a late reply or lifecycle change.
The final eligibility check and Android's reboot call are separate operations.
Recovery cannot be recalled once Android accepts the request.

## Verification

Run `python3 -m unittest haretic.tests.test_watchdog_increment -v` with JDK 17.
The host suite applies the hook to a temporary copy of the cached pinned ATM
source when available and compiles the policy against deterministic Android
doubles. It checks foreground and user restrictions, crash and binder death,
launcher exit even after reservation, stale replies, timing, bounded retries,
storage failure, persistence across simulated restarts and reader-only rearming.

Framework compilation, real schedulePing semantics, device storage and SELinux
behavior, boot, ANR dialogs, owner enrollment, recovery and launcher exit all
require separate validation. A hidden or dead HOME, a responsive main thread
with broken rendering and a stalled system_server are outside this detector.
No device operation is part of the host suite.
