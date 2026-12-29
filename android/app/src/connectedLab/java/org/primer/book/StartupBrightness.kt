package org.primer.book

import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.provider.Settings
import android.util.Log
import org.primer.policy.PrimerAdmin

/** Run once from the serial book-opening worker after user storage is unlocked. */
internal fun Context.applyStartupBrightness() {
    try {
        val policy = getSystemService(DevicePolicyManager::class.java)
        if (!policy.isDeviceOwnerApp(packageName)) return
        val boot = Settings.Global.getInt(contentResolver, Settings.Global.BOOT_COUNT, -1)
        val prefs = getSharedPreferences("display", Context.MODE_PRIVATE)
        val admin = ComponentName(this, PrimerAdmin::class.java)
        setBootDefault(boot, prefs.getInt("appliedBoot", -1), { name, value ->
            policy.setSystemSetting(admin, name, value.toString())
        }, {
            check(prefs.edit().putInt("appliedBoot", boot).commit())
        })
    } catch (_: Exception) {
        // A display preference must never interfere with opening the book.
        Log.w("Primer", "Could not set startup brightness")
    }
}

internal fun setBootDefault(boot: Int, applied: Int, set: (String, Int) -> Unit, record: () -> Unit) {
    if (boot < 0 || boot == applied) return
    set(Settings.System.SCREEN_BRIGHTNESS_MODE, Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL)
    set(Settings.System.SCREEN_BRIGHTNESS, 255)
    record()
}
