# Haretic lock task denial

From the PrimerOS root, run with JDK 17 and Python 3.9+.

```sh
JAVA_HOME=/opt/homebrew/opt/openjdk@17 haretic/framework/test.py .local/framework
```

Omit the directory to retrieve three Java files from the pinned GitHub revision.
The script verifies SHA-256, checks and applies the patch in temporary storage,
then compiles and executes excerpts of the patched code with Java stand-ins.
The host tests cover cancellation, result delivery, options cleanup, reuse,
other users and roots, emergency predicates, screen pinning and allowed launches.

For a future framework build, use a clean haretic/android_frameworks_base
checkout at deae936a3562542ec9cdba9b676e2d9b4d480539. From frameworks/base,
run `git apply --check /path/to/primer-os/haretic/framework/primer.patch` before
applying with `git apply`. Rebuild system_server as part of the complete image.

The policy must enable LOCK_TASK_FEATURE_BLOCK_ACTIVITY_START_IN_TASK.
Only a denial from isActivityAllowed can trigger the cancellation. The root task
and root activity must both identify org.primer.book and match the target user.
Emergency calls and wireless alerts retain the upstream path. Earlier interceptors,
other denial paths and direct launches of BlockedAppActivity are outside scope.
Verify the real framework build, emergency behavior, actual policy and escape
matrix separately. Host tests do not establish those results.
