package org.primer.book

import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import primer.ButtonGestureDetector

/** Android uptime and callbacks on the receiver's looper. */
internal class ButtonHandler(private val handler: Handler = Handler(Looper.getMainLooper())) :
    ButtonGestureDetector.Scheduler {
    override fun uptimeMillis() = SystemClock.uptimeMillis()
    override fun postAtTime(task: Runnable, uptimeMillis: Long) {
        handler.postAtTime(task, uptimeMillis)
    }
    override fun removeCallbacks(task: Runnable) { handler.removeCallbacks(task) }
}
