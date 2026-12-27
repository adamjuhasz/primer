package org.primer.book

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ApplicationInfo
import android.os.Build
import android.os.SystemClock

/** Solely for supervised stockFault runs. No receiver in stockLab or the appliance. */
class StockFaultApplication : StockApplication() {
    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        if (activity !is BookActivity || Build.VERSION.SDK_INT < 33 ||
            applicationInfo.flags and ApplicationInfo.FLAG_TEST_ONLY == 0) return
        val control = object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) {
                if (intent.`package` != packageName || !activity.hasWindowFocus() ||
                    !activity.lockedAndAwake()) return
                val action = intent.action
                // Complete broadcast delivery before stalling the reader's UI looper.
                activity.window.decorView.postDelayed({
                    if (!activity.hasWindowFocus() || !activity.lockedAndAwake()) return@postDelayed
                    when (action) {
                        CRASH -> error("Primer controlled reader crash")
                        STALL -> SystemClock.sleep(25_000L)
                    }
                }, 250L)
            }
        }
        activity.registerReceiver(control, IntentFilter(CRASH).apply { addAction(STALL) },
            android.Manifest.permission.DUMP, null, Context.RECEIVER_EXPORTED)
        receiver = control
    }

    private var receiver: BroadcastReceiver? = null
    override fun onActivityPaused(activity: Activity) {
        if (activity is BookActivity) {
            receiver?.let { activity.unregisterReceiver(it) }
            receiver = null
        }
        super.onActivityPaused(activity)
    }

    private companion object {
        const val CRASH = "org.primer.book.TEST_CRASH"
        const val STALL = "org.primer.book.TEST_STALL"
    }
}
