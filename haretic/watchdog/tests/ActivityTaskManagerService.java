package com.android.server.wm;

import android.app.ActivityManager;
import android.app.ApplicationExitInfo;
import android.app.IApplicationThread;
import android.os.PowerManager;

class ActivityTaskManagerService {
    final Object mGlobalLock = new Object();
    boolean sleeping;
    boolean keyguard;
    boolean owner = true;
    ActivityRecord top = new ActivityRecord();
    final LockTaskController lock = new LockTaskController();
    int kills;
    PowerManager power = new PowerManager();

    boolean isSleepingOrShuttingDownLocked() { return sleeping; }
    boolean isDeviceOwner(int uid) { return owner && uid == 12345; }
    LockTaskController getLockTaskController() { return lock; }

    final class Keyguard {
        boolean isKeyguardLocked(int display) { return keyguard; }
    }
    final Keyguard mKeyguardController = new Keyguard();

    final class Root {
        ActivityRecord getTopResumedActivity() { return top; }
    }
    final Root mRootWindowContainer = new Root();

    static class WindowManager {
        int mCurrentUserId;
    }
    final WindowManager mWindowManager = new WindowManager();

    final class Context {
        <T> T getSystemService(Class<T> type) { return type.cast(power); }
    }
    final Context mContext = new Context();

    final class ActivityManagerInternal {
        void killApplicationSync(String name, int appId, int user, String reason, int code) {
            assert !Thread.holdsLock(mGlobalLock);
            assert name.equals("org.primer.book") && appId == 12345 && user == 0;
            assert code == ApplicationExitInfo.REASON_ANR;
            kills++;
        }
    }
    final ActivityManagerInternal mAmInternal = new ActivityManagerInternal();
}

class LockTaskController {
    int mode = ActivityManager.LOCK_TASK_MODE_LOCKED;
    Object root;
    int getLockTaskModeState() { return mode; }
    Object getRootTask() { return root; }
}

class ActivityRecord {
    String packageName = "org.primer.book";
    int mUserId;
    int display;
    boolean home = true;
    final Object task = new Object();
    final Process app = new Process();
    final DisplayContent mDisplayContent = new DisplayContent();

    int getUid() { return 12345; }
    int getDisplayId() { return display; }
    boolean isActivityTypeHome() { return home; }
    Object getTask() { return task; }

    static class Process {
        IApplicationThread thread;
        boolean hasThread() { return thread != null; }
        IApplicationThread getThread() { return thread; }
    }
    final class DisplayContent {
        WindowState mCurrentFocus = new WindowState(ActivityRecord.this);
    }
}

class WindowState {
    ActivityRecord mActivityRecord;
    int uid = 12345;
    WindowState(ActivityRecord record) { mActivityRecord = record; }
    int getOwningUid() { return uid; }
}
