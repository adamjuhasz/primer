package com.android.server.wm;

import android.app.ActivityManager;
import android.app.IApplicationThread;
import android.os.Environment;
import android.os.Handler;
import android.os.PowerManager;
import android.os.RemoteCallback;
import android.os.RemoteException;
import android.os.SystemClock;
import android.view.Display;

import com.android.server.IoThread;

/** Second-line recovery for connectedLab. The app owns reader restarts. */
final class PrimerWatchdog {
    private static final String BOOK = "org.primer.book";
    private static final String HOME = BOOK + ".HomeActivity";
    private static final String READER = BOOK + ".BookActivity";
    private static final long INTERVAL = 30_000L;
    private static final long STABLE = 600_000L;

    private final ActivityTaskManagerService atm;
    private final Handler handler;
    private final RebootGuard guard = new RebootGuard(Environment.getDataSystemDirectory());
    private final Runnable tick = this::ping;
    private final Runnable check = this::confirm;
    private final Runnable deadline = this::timeout;
    private volatile long generation;
    private long healthySince = -1;
    private boolean cleared;
    private boolean attempted;
    private ActivityRecord pending;
    private IApplicationThread thread;

    PrimerWatchdog(ActivityTaskManagerService service, Handler h) {
        atm = service;
        handler = h;
    }

    // Under mGlobalLock. Only the exact locked HOME task may participate.
    private ActivityRecord target(boolean requireFocus) {
        if (atm.isSleepingOrShuttingDownLocked()) return null;
        final ActivityRecord r = atm.mRootWindowContainer.getTopResumedActivity();
        if (r == null || !BOOK.equals(r.packageName) || !atm.isDeviceOwner(r.getUid())
                || r.mUserId != atm.mWindowManager.mCurrentUserId
                || r.getDisplayId() != Display.DEFAULT_DISPLAY) return null;
        final LockTaskController lock = atm.getLockTaskController();
        final Task task = r.getTask();
        if (task == null || task != lock.getRootTask()
                || lock.getLockTaskModeState() != ActivityManager.LOCK_TASK_MODE_LOCKED) return null;
        final ActivityRecord root = task.getRootActivity();
        if (root == null || !root.isActivityTypeHome() || root.getUid() != r.getUid()
                || !HOME.equals(root.mActivityComponent.getClassName())
                || (r != root && !READER.equals(r.mActivityComponent.getClassName()))) return null;
        if (!requireFocus) return r;
        if (r.app == null || !r.app.hasThread() || r.mDisplayContent == null
                || atm.mKeyguardController.isKeyguardLocked(Display.DEFAULT_DISPLAY)) return null;
        final WindowState focus = r.mDisplayContent.mCurrentFocus;
        return focus != null && focus.mActivityRecord == r && focus.getOwningUid() == r.getUid()
                ? r : null;
    }

    // ATM handler only. Invalidate outstanding pongs and reservations on transitions.
    void refresh() {
        cancel();
        healthySince = -1;
        synchronized (atm.mGlobalLock) {
            if (target(false) == null) return;
        }
        handler.postDelayed(tick, INTERVAL);
    }

    private void cancel() {
        generation++;
        handler.removeCallbacks(tick);
        handler.removeCallbacks(check);
        handler.removeCallbacks(deadline);
        pending = null;
        thread = null;
    }

    private boolean active(long ticket, ActivityRecord activity, IApplicationThread process) {
        if (ticket != generation || activity == null
                || !atm.mAmInternal.isUserRunning(activity.mUserId, ActivityManager.FLAG_AND_UNLOCKED)) {
            return false;
        }
        synchronized (atm.mGlobalLock) {
            return generation == ticket && activity == target(true)
                    && activity.app.getThread() == process;
        }
    }

    private void ping() {
        synchronized (atm.mGlobalLock) {
            pending = target(true);
            if (pending != null) thread = pending.app.getThread();
        }
        handler.postDelayed(check, INTERVAL);
        send();
    }

    private void confirm() {
        healthySince = -1;
        handler.postDelayed(deadline, INTERVAL);
        send();
    }

    private void send() {
        final long ticket = generation;
        if (!active(ticket, pending, thread)) {
            refresh();
            return;
        }
        try {
            thread.schedulePing(new RemoteCallback(result -> pong(ticket), handler));
        } catch (RemoteException dead) {
            refresh();
        }
    }

    private void pong(long ticket) {
        if (ticket != generation) return;
        if (!active(ticket, pending, thread)) {
            refresh();
            return;
        }
        // A responsive fallback HOME alone never rearms recovery after a reboot.
        final boolean reader = READER.equals(pending.mActivityComponent.getClassName());
        cancel();
        final long now = SystemClock.uptimeMillis();
        if (!reader) healthySince = -1;
        else if (healthySince < 0) healthySince = now;
        else if (!cleared && now - healthySince >= STABLE) {
            cleared = true;
            attempted = false;
            IoThread.getHandler().post(guard::clear);
        }
        handler.postDelayed(tick, INTERVAL);
    }

    private void timeout() {
        final long ticket = generation;
        final ActivityRecord activity = pending;
        final IApplicationThread process = thread;
        if (attempted) {
            // Bound queued pings even if Binder accepts calls to a stuck looper.
            // A late pong or the next ATM transition can resume monitoring.
            return;
        }
        if (!active(ticket, activity, process)) {
            refresh();
            return;
        }
        attempted = true;
        cleared = false;
        IoThread.getHandler().post(() -> {
            final boolean reserved = generation == ticket && guard.reserve();
            handler.post(() -> {
                if (generation != ticket) return;
                if (!reserved) return;
                if (!active(ticket, activity, process)) {
                    refresh();
                    return;
                }
                // Never wait for shutdown on the WM or IO thread.
                new Thread(() -> {
                    try {
                        final PowerManager power = atm.mContext.getSystemService(PowerManager.class);
                        if (power != null && power.isInteractive() && active(ticket, activity, process)) {
                            power.reboot(null);
                        }
                    } catch (SecurityException denied) {
                        // Keep the durable reservation even on denial.
                    } finally {
                        handler.post(() -> {
                            if (generation == ticket) refresh();
                        });
                    }
                }, "PrimerRecovery").start();
            });
        });
    }
}
