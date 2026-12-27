package org.primer.book

import android.app.Activity
import android.app.ActivityManager
import android.app.Application
import android.app.KeyguardManager
import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.os.Bundle
import android.os.PowerManager
import android.os.UserManager
import android.view.KeyEvent
import org.primer.policy.Kiosk
import primer.Event
import primer.content.PageSource

// Only the supervised stock lab variant can export story pages or inference logs.
internal const val ALLOW_SHELL_HISTORY = false

/** The OS watchdog pings the HOME main thread directly. No separate app service or task. */
open class ReaderApplication : Application(), Application.ActivityLifecycleCallbacks {
    override fun onCreate() {
        super.onCreate()
        registerActivityLifecycleCallbacks(this)
    }

    override fun onActivityCreated(activity: Activity, state: Bundle?) = Unit
    override fun onActivityStarted(activity: Activity) = Unit
    override fun onActivityResumed(activity: Activity) = Unit
    override fun onActivityPaused(activity: Activity) = Unit
    override fun onActivityStopped(activity: Activity) = Unit
    override fun onActivitySaveInstanceState(activity: Activity, state: Bundle) = Unit
    override fun onActivityDestroyed(activity: Activity) = Unit
}

internal fun Context.lockedAndAwake(): Boolean {
    val policy = getSystemService(DevicePolicyManager::class.java)
    val home = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
    return applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0 &&
        getSystemService(PowerManager::class.java).isInteractive &&
        getSystemService(UserManager::class.java).isUserUnlocked &&
        !getSystemService(KeyguardManager::class.java).isKeyguardLocked &&
        policy.isDeviceOwnerApp(packageName) && policy.isLockTaskPermitted(packageName) &&
        home.resolveActivity(packageManager) == ComponentName(this, BookActivity::class.java) &&
        getSystemService(ActivityManager::class.java).lockTaskModeState == ActivityManager.LOCK_TASK_MODE_LOCKED
}

@Suppress("UNUSED_PARAMETER")
object Edition {
    const val requiresLock = true
    fun enter(activity: Activity, verified: (Boolean) -> Unit) {
        fun confirm(locked: Boolean) {
            verified(locked && runCatching { activity.lockedAndAwake() }.getOrDefault(false))
        }
        confirm(runCatching { Kiosk.enter(activity, ::confirm, allowPowerMenu = false) }.getOrDefault(false))
    }

    fun key(code: Int) = when (code) {
        KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_LEFT -> Event.WheelPrevious
        KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_DPAD_RIGHT -> Event.WheelNext
        else -> null
    }

    fun open(context: Context): PageSource = (context.applicationContext as ConnectedApplication).pages()
    fun fault(e: Exception) = Unit
    fun trace(line: String) = Unit
}
