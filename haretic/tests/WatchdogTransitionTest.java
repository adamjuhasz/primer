package com.android.server.wm;

import android.os.Environment;
import android.os.Handler;
import android.os.RemoteCallback;
import android.os.SystemClock;
import com.android.server.IoThread;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.function.Consumer;

/** Drive the real watchdog across separate WM and IO queues with a virtual clock. */
public final class WatchdogTransitionTest {
    private static final long INTERVAL = 30_000;
    private final Handler wm = new Handler();
    private final ActivityTaskManagerService atm = new ActivityTaskManagerService();
    private final PrimerWatchdog watchdog;
    private RemoteCallback ping;

    private WatchdogTransitionTest() {
        SystemClock.now = 0;
        IoThread.handler = new Handler();
        var home = new ActivityRecord();
        home.mActivityComponent.name = "org.primer.book.HomeActivity";
        home.task.root = home;
        atm.lock.root = home.task;
        atm.top.task = home.task;
        atm.top.home = false;
        atm.top.app.thread = callback -> ping = callback;
        watchdog = new PrimerWatchdog(atm, wm);
        watchdog.refresh();
    }

    private void reply() {
        ping.sendResult(null);
        wm.advance(0);
    }

    private void expire() {
        wm.advance(3 * INTERVAL);
        assert IoThread.handler.pending() == 1;
    }

    private static void transitionsAfterReservation(Path marker) throws Exception {
        List<Consumer<ActivityTaskManagerService>> changes = List.of(
                a -> a.sleeping = true,
                a -> a.top.mDisplayContent.mCurrentFocus = new WindowState(new ActivityRecord()),
                a -> a.top.app.thread = callback -> {},
                a -> a.top = a.lock.root.root);
        for (var change : changes) {
            var test = new WatchdogTransitionTest();
            test.expire();
            IoThread.handler.advance(0);
            assert Files.exists(marker);
            // No explicit refresh. The WM continuation must revalidate the original target.
            change.accept(test.atm);
            test.wm.advance(0);
            assert test.atm.power.attempts == 0;
            assert test.wm.pending() == (test.atm.sleeping ? 0 : 1);
            Files.delete(marker);
        }
    }

    private static void staleRecovery(Path marker) throws Exception {
        var test = new WatchdogTransitionTest();
        test.expire();
        test.watchdog.refresh();
        IoThread.handler.advance(0);
        test.wm.advance(0);
        assert Files.notExists(marker);
        assert test.atm.power.attempts == 0;

        test = new WatchdogTransitionTest();
        test.expire();
        // A late pong is queued before the reservation result reaches WM.
        test.ping.sendResult(null);
        IoThread.handler.advance(0);
        test.wm.advance(0);
        assert Files.exists(marker);
        assert test.atm.power.attempts == 0 && test.wm.pending() == 1;
        Files.delete(marker);
    }

    private static void interruptedHealth(Path marker) throws Exception {
        Files.createFile(marker);
        var test = new WatchdogTransitionTest();
        for (int i = 0; i < 20; i++) {
            test.wm.advance(INTERVAL);
            test.reply();
        }
        // A missed first ping resets the stable interval even if the confirmation succeeds.
        test.wm.advance(2 * INTERVAL);
        test.reply();
        for (int i = 1; i <= 20; i++) {
            test.wm.advance(INTERVAL);
            test.reply();
            IoThread.handler.advance(0);
            assert Files.exists(marker) == (i < 20);
        }
    }

    public static void main(String[] args) throws Exception {
        var directory = Files.createTempDirectory("primer-watchdog-transitions");
        Environment.directory = directory.toFile();
        var marker = directory.resolve("primer-recovery-attempted");
        try {
            transitionsAfterReservation(marker);
            staleRecovery(marker);
            interruptedHealth(marker);
        } finally {
            Files.deleteIfExists(marker);
            Files.delete(directory);
        }
    }
}
