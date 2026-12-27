package org.primer.book

import android.app.Activity
import android.content.Context
import android.util.Log
import android.view.KeyEvent
import org.primer.policy.Kiosk
import primer.Event
import primer.content.Book
import primer.content.PackStore
import java.io.File

object Edition {
    const val requiresLock = false
    fun enter(activity: Activity, verified: (Boolean) -> Unit) {
        val locked = runCatching { Kiosk.enter(activity) }.getOrElse {
            Log.e("Primer", "policy failed", it)
            false
        }
        Log.i("Primer", "locked=$locked")
        verified(true)
    }

    fun key(code: Int) = when (code) {
        // Virtual wheel pairs for app mode (vertical) and arrows mode (horizontal).
        // No generic volume, power or navigation-key interception.
        KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_UP -> Event.WheelPrevious
        KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_DPAD_DOWN -> Event.WheelNext
        else -> null
    }

    fun open(context: Context): Book? {
        if (File(context.filesDir, "simulate-missing-key").isDirectory) return null
        // One-shot parent restart in the disposable harness only.
        if (File(context.filesDir, "restart-test-book").delete()) {
            android.util.AtomicFile(File(context.filesDir, "position")).delete()
        }
        val key = context.assets.open("TEST.der").use { it.readBytes() }
        val store = PackStore(File(context.filesDir, "books"), mapOf("test-v1" to key)) {
            val probe = bitmap(it)
            probe?.recycle() // Validation only. Never shared with Canvas.
            probe != null
        }
        if (File(context.filesDir, "rollback-test-book").delete()) {
            return try { store.rollback() } catch (e: Exception) {
                fault(e)
                store.load()
            }
        }
        val incoming = File(context.filesDir, "incoming.primer")
        if (incoming.isFile) {
            try {
                return incoming.inputStream().use { store.install(it) }
            } catch (e: Exception) {
                Log.w("Primer", "staging rejected", e)
            } finally {
                incoming.delete()
            }
        }
        return store.load()
    }

    fun fault(e: Exception) { Log.e("Primer", "reader failure", e) }
    fun trace(line: String) { Log.d("Primer", line) }
}
