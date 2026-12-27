package com.android.server.wm;

import android.app.ActivityManager;
import android.os.Environment;
import android.os.Handler;
import android.os.RemoteCallback;
import android.os.RemoteException;
import android.os.SystemClock;
import com.android.server.IoThread;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.function.Consumer;

public final class PrimerWatchdogTest {
    private static final long INTERVAL = 10_000;
    private static final long TIMEOUT = 12_000;
    private static final long BACKOFF = 60_000;

    private final Handler wm = new Handler();
    private final Handler main = new Handler();
    private final ActivityTaskManagerService atm = new ActivityTaskManagerService();
    private final PrimerWatchdog watchdog;
    private int pings;
    private boolean dead;

    private PrimerWatchdogTest() {
        SystemClock.now = 0;
        IoThread.handler = new Handler();
        atm.lock.root = atm.top.task;
        atm.top.app.thread = this::ping;
        watchdog = new PrimerWatchdog(atm, wm);
        watchdog.refresh();
    }

    private void ping(RemoteCallback callback) throws RemoteException {
        assert !Thread.holdsLock(atm.mGlobalLock);
        if (dead) throw new RemoteException();
        pings++;
        main.post(() -> callback.sendResult(null));
    }

    private void reply() {
        main.advance(0);
        wm.advance(0);
    }

    private void firstTimeout() {
        wm.advance(INTERVAL + TIMEOUT - 1);
        assert pings == 1 && atm.kills == 0;
        wm.advance(1);
        assert atm.kills == 1 && wm.pending() == 1;
        wm.advance(BACKOFF - 1);
        assert pings == 1 && atm.kills == 1;
        wm.advance(1);
        assert pings == 2;
    }

    private static void eligibility() {
        List<Consumer<ActivityTaskManagerService>> changes = List.of(
                a -> a.sleeping = true,
                a -> a.keyguard = true,
                a -> a.owner = false,
                a -> a.top.packageName = "org.primer.book.other",
                a -> a.top.home = false,
                a -> a.top.display = 1,
                a -> a.mWindowManager.mCurrentUserId = 10,
                a -> a.top.app.thread = null,
                a -> a.top = null,
                a -> a.lock.mode = ActivityManager.LOCK_TASK_MODE_PINNED,
                a -> a.lock.root = new Object(),
                a -> a.top.mDisplayContent.mCurrentFocus = null,
                a -> a.top.mDisplayContent.mCurrentFocus.uid = 12346,
                a -> a.top.mDisplayContent.mCurrentFocus.mActivityRecord = new ActivityRecord());
        for (var change : changes) {
            var before = new PrimerWatchdogTest();
            change.accept(before.atm);
            before.wm.advance(3 * INTERVAL);
            assert before.pings == 0 && before.atm.kills == 0;
            var during = new PrimerWatchdogTest();
            during.wm.advance(INTERVAL);
            change.accept(during.atm);
            during.wm.advance(TIMEOUT);
            assert during.pings == 1 && during.atm.kills == 0;
            assert IoThread.handler.pending() == 0;
        }
    }

    private static void staleCallbacks() {
        var test = new PrimerWatchdogTest();
        test.wm.advance(INTERVAL);
        test.atm.sleeping = true;
        test.watchdog.refresh();
        assert test.wm.pending() == 0;
        test.atm.sleeping = false;
        test.watchdog.refresh();
        test.wm.advance(INTERVAL);
        test.reply();
        test.wm.advance(INTERVAL);
        assert test.pings == 3 && test.atm.kills == 0;

        test = new PrimerWatchdogTest();
        test.wm.advance(INTERVAL);
        test.atm.top.app.thread = callback -> {};
        test.reply();
        test.wm.advance(TIMEOUT);
        assert test.atm.kills == 0;
        test.wm.advance(INTERVAL);
        assert test.atm.kills == 1;

        test = new PrimerWatchdogTest();
        test.dead = true;
        test.wm.advance(3 * INTERVAL);
        assert test.atm.kills == 0 && test.wm.pending() == 1;

        test = new PrimerWatchdogTest();
        test.firstTimeout();
        test.reply();
        test.wm.advance(INTERVAL + TIMEOUT);
        assert IoThread.handler.pending() == 1;
        test.atm.sleeping = true;
        test.watchdog.refresh();
        IoThread.handler.advance(0);
        test.wm.advance(0);
        assert test.atm.kills == 1 && test.atm.power.attempts == 0;
    }

    private static void recovery(Path marker) throws Exception {
        var test = new PrimerWatchdogTest();
        test.firstTimeout();
        test.wm.advance(TIMEOUT);
        assert IoThread.handler.pending() == 1 && Files.notExists(marker);
        test.atm.power.denied = true;
        IoThread.handler.advance(0);
        assert Files.exists(marker) && test.atm.power.attempts == 0;
        test.wm.advance(0);
        test.wm.awaitPost();
        test.wm.advance(0);
        assert test.atm.power.attempts == 1 && test.atm.kills == 2;

        // Simulate a new system_server with the existing durable reservation.
        test = new PrimerWatchdogTest();
        test.firstTimeout();
        for (int attempt = 0; attempt < 3; attempt++) {
            test.wm.advance(TIMEOUT);
            IoThread.handler.advance(0);
            test.wm.advance(0);
            assert test.atm.power.attempts == 0 && test.atm.kills == attempt + 2;
            test.wm.advance(BACKOFF);
        }
        test.reply();
        for (int i = 1; i <= 60; i++) {
            test.wm.advance(INTERVAL);
            test.reply();
            IoThread.handler.advance(0);
            assert Files.exists(marker) == (i < 60);
        }
        assert test.atm.kills == 4 && test.wm.pending() == 1;
    }

    private static void cancelEscalation(Path marker) throws Exception {
        var test = new PrimerWatchdogTest();
        test.firstTimeout();
        test.reply();
        test.wm.advance(INTERVAL + TIMEOUT);
        assert IoThread.handler.pending() == 1;
        test.reply();
        IoThread.handler.advance(0);
        test.wm.advance(0);
        assert test.atm.kills == 1 && test.atm.power.attempts == 0;

        Files.deleteIfExists(marker);
        test = new PrimerWatchdogTest();
        test.firstTimeout();
        test.wm.advance(TIMEOUT);
        test.atm.power.interactive = false;
        IoThread.handler.advance(0);
        test.wm.advance(0);
        assert test.atm.kills == 1 && test.atm.power.attempts == 0;
    }

    public static void main(String[] args) throws Exception {
        Path directory = Files.createTempDirectory("primer-watchdog-");
        Path marker = directory.resolve("primer-recovery-attempted");
        Environment.directory = directory.toFile();
        try {
            eligibility();
            staleCallbacks();
            Files.deleteIfExists(marker);
            cancelEscalation(marker);
            Files.deleteIfExists(marker);
            recovery(marker);
            System.out.println("PASS_HOST watchdog heartbeat, eligibility, stale replies, backoff and reboot guard");
        } finally {
            Files.deleteIfExists(marker);
            Files.deleteIfExists(directory);
        }
    }
}
