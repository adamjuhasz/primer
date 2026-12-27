@file:Suppress("UNUSED_PARAMETER")
package org.primer.book

import android.app.Activity
import android.content.Context
import android.view.KeyEvent
import org.primer.policy.Kiosk
import primer.Event
import primer.content.Book

object Edition {
    const val requiresLock = true
    fun enter(activity: Activity, verified: (Boolean) -> Unit) {
        val locked = runCatching {
            check(activity.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE == 0)
            Kiosk.enter(activity, verified)
        }.getOrDefault(false)
        verified(locked)
    }

    fun key(code: Int) = when (code) {
        KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_UP -> Event.WheelPrevious
        KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_DPAD_DOWN -> Event.WheelNext
        else -> null
    }

    fun open(context: Context): Book? = BundledBook.open(context)
    fun fault(e: Exception) = Unit
    fun trace(line: String) = Unit
}
