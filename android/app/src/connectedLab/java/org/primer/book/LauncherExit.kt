package org.primer.book

import android.app.Activity
import android.app.ActivityManager
import android.app.KeyguardManager
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle

internal data class LauncherTarget(val packageName: String, val name: String, val exported: Boolean, val enabled: Boolean)

// Check uniqueness before eligibility. Never pick one usable activity from an ambiguous result.
internal fun systemLauncher(matches: List<LauncherTarget>) = matches.singleOrNull()?.takeIf {
    it.packageName == PrimerLink.LAUNCHER && it.exported && it.enabled
}

internal fun returnToPrimer(resolvedPackage: String?, readerPackage: String, launchHome: () -> Unit) {
    if (resolvedPackage == readerPackage) launchHome()
}

/** Main-thread dismissal callbacks and the timeout share a single launch attempt. */
internal class LauncherHandoff(private val launch: () -> Unit, private val failed: () -> Unit) {
    private var completed = false

    fun complete(active: Boolean) {
        if (!active || completed) return
        completed = true
        try {
            launch()
        } catch (_: RuntimeException) {
            failed()
        }
    }
}

private fun home() = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

/** Keep Primer as the boot HOME. Only the explicit two-stroke action leaves this task. */
@Suppress("DEPRECATION")
internal fun BookActivity.openSystemLauncher(): Boolean {
    val target = runCatching {
        check(lockedAndAwake())
        val intent = home().setPackage(PrimerLink.LAUNCHER)
        val flags = PackageManager.MATCH_DEFAULT_ONLY or PackageManager.MATCH_SYSTEM_ONLY
        val info = systemLauncher(packageManager.queryIntentActivities(intent, flags).map {
            val activity = it.activityInfo
            LauncherTarget(activity.packageName, activity.name, activity.exported, activity.enabled)
        }) ?: return false
        intent.setComponent(ComponentName(info.packageName, info.name))
    }.getOrNull() ?: return false
    val manager = getSystemService(ActivityManager::class.java)
    val keyguard = getSystemService(KeyguardManager::class.java)
    val task = runCatching {
        manager.appTasks.single { it.taskInfo.taskId == taskId }
    }.getOrNull() ?: return false

    val handoff = LauncherHandoff(
        launch = {
            startActivity(target)
            task.finishAndRemoveTask()
        },
        failed = {
            if (manager.lockTaskModeState == ActivityManager.LOCK_TASK_MODE_NONE) {
                runCatching { startLockTask() }
            }
            setShowWhenLocked(false)
            exitFailed()
        }
    )
    fun launch() = handoff.complete(!isDestroyed && !isFinishing)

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
        returnToPrimer(intent.resolveActivity(packageManager)?.packageName, packageName) { startActivity(intent) }
        finish()
    }
}
