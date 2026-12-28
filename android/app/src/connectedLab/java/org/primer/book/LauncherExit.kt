package org.primer.book

import android.app.Activity
import android.app.ActivityManager
import android.app.KeyguardManager
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle

private fun home() = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

/** Keep Primer as the boot HOME. Only the explicit two-stroke action leaves this task. */
@Suppress("DEPRECATION")
internal fun BookActivity.openSystemLauncher(): Boolean {
    val target = runCatching {
        check(lockedAndAwake())
        val intent = home().setPackage("com.android.launcher3")
        val flags = PackageManager.MATCH_DEFAULT_ONLY or PackageManager.MATCH_SYSTEM_ONLY
        val info = packageManager.queryIntentActivities(intent, flags).single().activityInfo
        check(info.exported && info.enabled && info.packageName == "com.android.launcher3")
        intent.setComponent(ComponentName(info.packageName, info.name))
    }.getOrNull() ?: return false
    val manager = getSystemService(ActivityManager::class.java)
    val keyguard = getSystemService(KeyguardManager::class.java)
    val task = runCatching {
        manager.appTasks.single { it.taskInfo.taskId == taskId }
    }.getOrNull() ?: return false

    var completed = false
    fun launch() {
        if (completed || isDestroyed || isFinishing) return
        completed = true
        try {
            startActivity(target)
            task.finishAndRemoveTask()
        } catch (_: RuntimeException) {
            if (manager.lockTaskModeState == ActivityManager.LOCK_TASK_MODE_NONE) {
                runCatching { startLockTask() }
            }
            setShowWhenLocked(false)
            exitFailed()
        }
    }

    // Ending lock task can asynchronously restore the swipe screen after sleep.
    // Leave a real device credential entirely to Android.
    val swipeOnly = !keyguard.isDeviceSecure
    try {
        if (swipeOnly) setShowWhenLocked(true)
        stopLockTask()
    } catch (_: RuntimeException) {
        if (swipeOnly) setShowWhenLocked(false)
        return false
    }
    if (!swipeOnly) launch() else window.decorView.postDelayed({
        if (isDestroyed || isFinishing) return@postDelayed
        if (!keyguard.isKeyguardLocked || keyguard.isDeviceSecure) {
            launch()
            return@postDelayed
        }
        // SystemUI can spend two seconds bringing the swipe screen back after sleep.
        // Removing this window during that transition can cancel the dismissal.
        window.decorView.postDelayed({ launch() }, 3500)
        runCatching {
            keyguard.requestDismissKeyguard(this, object : KeyguardManager.KeyguardDismissCallback() {
                override fun onDismissSucceeded() = launch()
                override fun onDismissCancelled() = launch()
                override fun onDismissError() = launch()
            })
        }.onFailure { launch() }
    }, 250)
    return true
}

/** Launch HOME implicitly so Android classifies the reader as HOME for its watchdog. */
class ReturnToPrimerActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val intent = home()
        if (intent.resolveActivity(packageManager)?.packageName == packageName) startActivity(intent)
        finish()
    }
}
