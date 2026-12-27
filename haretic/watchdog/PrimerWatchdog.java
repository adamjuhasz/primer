package com.android.server.wm;

import android.app.ActivityManager;
import android.app.ApplicationExitInfo;
import android.app.IApplicationThread;
import android.os.Environment;
import android.os.Handler;
import android.os.PowerManager;
import android.os.RemoteCallback;
import android.os.RemoteException;
import android.os.SystemClock;
import android.os.UserHandle;
import android.view.Display;

import com.android.server.IoThread;

/** Owned by the ATM handler. No alarms, wake locks, app receiver or daemon. */
final class PrimerWatchdog {
    private static final String BOOK = "org.primer.book";
    private static final long INTERVAL = 10_000L;
    private static final long TIMEOUT = 12_000L;
    private static final long STABLE = 600_000L;
    private static final long BACKOFF = 60_000L;

    private final ActivityTaskManagerService atm;
    private final Handler handler;
    private final RebootGuard guard = new RebootGuard(Environment.getDataSystemDirectory());
    private final Runnable tick = this::ping;
    private final Runnable deadline = this::timeout;
    private volatile long generation;
    private long healthySince = -1;
    private long retryAfter;
    private boolean failed;
    private boolean cleared;
    private ActivityRecord pending;
    private IApplicationThread process;

    PrimerWatchdog(ActivityTaskManagerService service, Handler h) {
        atm = service;
        handler = h;
    }

    // Call only under mGlobalLock. Never interrupt sleep, keyguard or a system dialog.
    private ActivityRecord target() {
        if (atm.isSleepingOrShuttingDownLocked()
                || atm.mKeyguardController.isKeyguardLocked(Display.DEFAULT_DISPLAY)) return null;
        final ActivityRecord r = atm.mRootWindowContainer.getTopResumedActivity();
        final LockTaskController lock = atm.getLockTaskController();
        if (r == null || r.app == null || !r.app.hasThread()
                || !BOOK.equals(r.packageName) || !r.isActivityTypeHome()
                || !atm.isDeviceOwner(r.getUid()) || r.mUserId != atm.mWindowManager.mCurrentUserId
                || r.getDisplayId() != Display.DEFAULT_DISPLAY
                || lock.getLockTaskModeState() != ActivityManager.LOCK_TASK_MODE_LOCKED
                || lock.getRootTask() == null || lock.getRootTask() != r.getTask()) return null;
        final WindowState focus = r.mDisplayContent.mCurrentFocus;
        return focus != null && focus.mActivityRecord == r && focus.getOwningUid() == r.getUid()
                ? r : null;
    }

    // Posted by ATM on resume and display state changes. No pings outside the owner HOME.
    void refresh() {
        cancel();
        healthySince = -1;
        synchronized (atm.mGlobalLock) {
            if (atm.isSleepingOrShuttingDownLocked()) return;
            ActivityRecord r = atm.mRootWindowContainer.getTopResumedActivity();
            if (r == null || !BOOK.equals(r.packageName) || !atm.isDeviceOwner(r.getUid())) return;
        }
        schedule();
    }

    private void cancel() {
        generation++;
        handler.removeCallbacks(tick);
        handler.removeCallbacks(deadline);
        pending = null;
        process = null;
    }

    private void schedule() {
        handler.postDelayed(tick, Math.max(INTERVAL, retryAfter - SystemClock.uptimeMillis()));
    }

    private void ping() {
        synchronized (atm.mGlobalLock) {
            pending = target();
            if (pending != null) process = pending.app.getThread();
        }
        if (pending == null) {
            // A system panel may own focus temporarily. Recheck only while the book is resumed.
            refresh();
            return;
        }
        final long ticket = ++generation;
        handler.postDelayed(deadline, TIMEOUT);
        try {
            process.schedulePing(new RemoteCallback(result -> pong(ticket), handler));
        } catch (RemoteException dead) {
            // Binder death and crash recovery belong to Android's HOME supervisor.
            refresh();
        }
    }

    private boolean sameTarget() {
        synchronized (atm.mGlobalLock) {
            return pending != null && pending == target() && pending.app.getThread() == process;
        }
    }

    private void pong(long ticket) {
        if (ticket != generation) return;
        if (!sameTarget()) {
            refresh();
            return;
        }
        cancel();
        final long now = SystemClock.uptimeMillis();
        if (healthySince < 0) healthySince = now;
        if (!cleared && now - healthySince >= STABLE) {
            cleared = true;
            failed = false;
            IoThread.getHandler().post(guard::clear);
        }
        schedule();
    }

    private void timeout() {
        if (!sameTarget()) {
            refresh();
            return;
        }
        healthySince = -1;
        cleared = false;
        if (!failed) {
            failed = true;
            restart();
            return;
        }
        // Reserve durably before reboot. A late pong, owner change or sleep cancels escalation.
        final long ticket = generation;
        IoThread.getHandler().post(() -> {
            final boolean reserved = guard.reserve();
            handler.post(() -> {
                if (generation != ticket) return;
                if (!reserved || !sameTarget()) {
                    restart();
                    return;
                }
                reboot(ticket);
            });
        });
    }

    private void reboot(long ticket) {
        final PowerManager power = atm.mContext.getSystemService(PowerManager.class);
        if (power == null || !power.isInteractive()) {
            refresh();
            return;
        }
        final ActivityRecord activity = pending;
        final IApplicationThread thread = process;
        // PowerManager can block until shutdown. Never block the WM or IO thread.
        new Thread(() -> {
            try {
                synchronized (atm.mGlobalLock) {
                    if (generation != ticket || activity != target()
                            || activity.app.getThread() != thread) return;
                }
                if (power.isInteractive() && generation == ticket) power.reboot(null);
            } catch (SecurityException denied) {
                // Fall back to HOME recovery if reboot is unavailable.
            } finally {
                handler.post(() -> {
                    if (generation == ticket) restart();
                });
            }
        }, "PrimerRecovery").start();
    }

    private void restart() {
        if (!sameTarget()) {
            refresh();
            return;
        }
        final int uid = pending.getUid();
        final int user = pending.mUserId;
        cancel();
        retryAfter = SystemClock.uptimeMillis() + BACKOFF;
        // Do not force-stop, clear storage, disable HOME, or change lock-task policy.
        atm.mAmInternal.killApplicationSync(BOOK, UserHandle.getAppId(uid), user,
                "Primer UI heartbeat timeout", ApplicationExitInfo.REASON_ANR);
        refresh();
    }
}
