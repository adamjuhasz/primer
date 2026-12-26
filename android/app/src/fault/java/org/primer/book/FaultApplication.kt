package org.primer.book

import android.app.Activity
import android.app.Application
import android.os.Build
import android.os.Bundle
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean

/** Dedicated test APK only. Simulate an internal uncaught reader exception once.
 * No exported control channel. The harness must arm it in private storage.
 */
class FaultApplication : Application(), Application.ActivityLifecycleCallbacks {
    private val checking = AtomicBoolean()

    override fun onCreate() {
        super.onCreate()
        if (Build.HARDWARE == "ranchu" && Build.FINGERPRINT.startsWith("Android/sdk_phone64_arm64/emu64a:14/")) {
            registerActivityLifecycleCallbacks(this)
        }
    }

    override fun onActivityResumed(activity: Activity) {
        if (activity !is BookActivity || !checking.compareAndSet(false, true)) return
        Thread({
            try {
                if (File(filesDir, "test-crash-once").delete()) {
                    activity.runOnUiThread { error("Primer synthetic fault") }
                }
            } finally { checking.set(false) }
        }, "test-fault").start()
    }

    override fun onActivityCreated(a: Activity, state: Bundle?) = Unit
    override fun onActivityStarted(a: Activity) = Unit
    override fun onActivityPaused(a: Activity) = Unit
    override fun onActivityStopped(a: Activity) = Unit
    override fun onActivitySaveInstanceState(a: Activity, state: Bundle) = Unit
    override fun onActivityDestroyed(a: Activity) = Unit
}
