package com.android.server.wm;

import android.os.Environment;
import android.os.Handler;
import android.os.RemoteCallback;
import android.os.RemoteException;
import android.os.SystemClock;
import com.android.server.IoThread;
import java.nio.file.Files;
import java.util.List;
import java.util.function.Consumer;

class Task {
    ActivityRecord root;
    ActivityRecord getRootActivity() { return root; }
}

class Component {
    String name = "org.primer.book.BookActivity";
    String getClassName() { return name; }
}

public final class FallbackTest {
    private final Handler wm = new Handler();
    private final ActivityTaskManagerService atm = new ActivityTaskManagerService();
    private final ActivityRecord home = new ActivityRecord();
    private final PrimerWatchdog watchdog;
    private RemoteCallback callback;
    private int pings;

    private FallbackTest() {
        SystemClock.now = 0;
        IoThread.handler = new Handler();
        home.mActivityComponent.name = "org.primer.book.HomeActivity";
        home.task.root = home;
        atm.lock.root = home.task;
        atm.top.task = home.task;
        atm.top.home = false;
        home.app.thread = atm.top.app.thread = c -> {
            assert !Thread.holdsLock(atm.mGlobalLock);
            callback = c;
            pings++;
        };
        watchdog = new PrimerWatchdog(atm, wm);
        watchdog.refresh();
    }

    private void recover() {
        callback.sendResult(null);
        wm.advance(0);
        IoThread.handler.advance(0);
    }

    private void freeze() {
        wm.advance(89_999);
        assert pings == 2 && IoThread.handler.pending() == 0;
        wm.advance(1);
        assert IoThread.handler.pending() == 1 && atm.kills == 0;
    }

    private static void cancellation() {
        List<Consumer<ActivityTaskManagerService>> changes = List.of(
                a -> a.lock.mode = 0, a -> a.lock.mode = 2, a -> a.owner = false,
                a -> a.sleeping = true, a -> a.keyguard = true, a -> a.lock.root = null,
                a -> a.top.packageName = "com.android.launcher3", a -> a.top.display = 1,
                a -> a.top.mActivityComponent.name = "org.primer.book.ReturnToPrimerActivity",
                a -> a.top.mDisplayContent.mCurrentFocus = null, a -> a.top = null,
                a -> a.top.app.thread = c -> {}, a -> a.mAmInternal.unlocked = false,
                a -> a.lock.root.root.home = false, a -> a.mWindowManager.mCurrentUserId = 1);
        for (var change : changes) {
            var test = new FallbackTest();
            test.wm.advance(60_000);
            change.accept(test.atm);
            test.wm.advance(30_000);
            assert IoThread.handler.pending() == 0 && test.atm.power.attempts == 0;
        }
        var test = new FallbackTest();
        test.atm.top.app.thread = c -> { throw new RemoteException(); };
        test.wm.advance(180_000);
        assert test.atm.kills == 0 && IoThread.handler.pending() == 0;
        test = new FallbackTest();
        test.wm.advance(30_000);
        var stale = test.callback;
        test.watchdog.refresh();
        test.wm.advance(30_000);
        stale.sendResult(null);
        test.wm.advance(60_000);
        assert test.pings == 3 && IoThread.handler.pending() == 1;
        test.recover();
        assert test.atm.power.attempts == 0;
    }

    public static void main(String[] args) throws Exception {
        var dir = Files.createTempDirectory("primer-stage3");
        var marker = dir.resolve("primer-recovery-attempted");
        Environment.directory = dir.toFile();
        try {
            cancellation();
            assert Files.notExists(marker);
            var test = new FallbackTest();
            test.freeze();
            IoThread.handler.advance(0);
            assert Files.exists(marker);
            test.atm.lock.mode = 0; // stopLockTask precedes Launcher3.
            test.wm.advance(0);
            assert test.atm.power.attempts == 0 && test.wm.pending() == 0;
            Files.delete(marker);

            test = new FallbackTest();
            test.freeze();
            IoThread.handler.advance(0);
            test.wm.advance(0);
            test.wm.awaitPost();
            assert test.atm.power.attempts == 1 && Files.exists(marker);
            Files.delete(marker);

            test = new FallbackTest();
            test.atm.power.denied = true;
            test.freeze();
            IoThread.handler.advance(0);
            test.wm.advance(0);
            test.wm.awaitPost();
            assert test.atm.power.attempts == 1 && test.atm.kills == 0 && Files.exists(marker);

            test = new FallbackTest();
            test.freeze();
            IoThread.handler.advance(0);
            test.wm.advance(600_000);
            assert test.atm.power.attempts == 0 && test.pings == 2;
            test.recover();
            for (int i = 1; i <= 20; i++) {
                test.wm.advance(30_000);
                test.recover();
                assert Files.exists(marker) == (i < 20);
            }
            test = new FallbackTest();
            test.atm.top = test.home;
            test.watchdog.refresh();
            test.freeze();
            test.atm.power.interactive = false;
            IoThread.handler.advance(0);
            test.wm.advance(0);
            test.wm.awaitPost();
            assert test.atm.power.attempts == 0;
            test.wm.advance(0);
            for (int i = 0; i < 25; i++) {
                test.wm.advance(30_000);
                test.recover();
            }
            assert Files.exists(marker);
        } finally {
            Files.deleteIfExists(marker);
            Files.delete(dir);
        }
    }
}
