package org.primer.probe

import android.graphics.Bitmap
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.view.InputDevice
import android.view.InputEvent
import android.view.KeyEvent
import android.view.MotionEvent
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.Configurator
import androidx.test.uiautomator.UiDevice
import java.io.File
import kotlin.random.Random
import org.junit.Test

/** Independent instrumentation process. The harness must verify the disposable AVD first. */
class EscapeTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val automation = instrumentation.uiAutomation
    private val device = UiDevice.getInstance(instrumentation)
    private val random = Random(481)
    private val keys = listOf(
        KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_HOME, KeyEvent.KEYCODE_APP_SWITCH,
        KeyEvent.KEYCODE_VOLUME_UP, KeyEvent.KEYCODE_VOLUME_DOWN,
        KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT,
    )
    private val width get() = device.displayWidth
    private val height get() = device.displayHeight
    private val expected = "org.primer.book"
    private var step = "preflight"
    private var observed: String? = null
    private var deadline = 0L

    @Test fun lockedBook() {
        check(Build.FINGERPRINT.contains("generic") || Build.FINGERPRINT.contains("sdk_gphone")) {
            "Expected disposable emulator image"
        }
        val capture = File(instrumentation.targetContext.filesDir, "escape.png")
        check(!capture.exists() || capture.delete())
        Configurator.getInstance().waitForIdleTimeout = 300
        deadline = SystemClock.elapsedRealtime() + 150_000
        try {
            check(device.currentPackageName == expected)
            verifyFocus()
            for (code in keys) {
                step = "explicit key $code"
                key(code)
                verifyFocus(250)
            }
            val center = width / 2
            val middle = height / 2
            val edges = listOf(
                1 to middle, width - 2 to middle, center to 1, center to height - 2,
            )
            for ((x, y) in edges) {
                step = "explicit edge $x,$y"
                gesture(x, y, center, middle)
                verifyFocus(350)
            }
            repeat(1000) { index ->
                step = "seed=481 index=$index"
                when (random.nextInt(4)) {
                    0, 1 -> key(keys.random(random))
                    2 -> {
                        val x = random.nextInt(width)
                        val y = random.nextInt(height)
                        gesture(x, y, x, y)
                    }
                    else -> gesture(random.nextInt(width), random.nextInt(height),
                        random.nextInt(width), random.nextInt(height))
                }
                verifyFocus()
            }
            step = "final"
            verifyFocus(500)
            check(device.currentPackageName == expected)
            instrumentation.sendStatus(0, Bundle().apply {
                putString("stream", "\nPrimer seed=481 explicit=11 random=1000 focus checks passed\n")
            })
        } catch (failure: Throwable) {
            val saved = runCatching {
                val bitmap = checkNotNull(automation.takeScreenshot())
                capture.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
            }.getOrDefault(false)
            throw AssertionError("step=$step foreground=$observed screenshot=$saved", failure)
        }
    }

    private fun verifyFocus(settleMs: Long = 35) {
        SystemClock.sleep(settleMs)
        val until = SystemClock.elapsedRealtime() + 300
        do {
            check(SystemClock.elapsedRealtime() < deadline) { "probe timed out" }
            observed = automation.rootInActiveWindow?.packageName?.toString()
            if (observed != null) break
            SystemClock.sleep(15)
        } while (SystemClock.elapsedRealtime() < until)
        check(observed == expected) { "unexpected active window $observed" }
    }

    private fun inject(event: InputEvent) {
        check(automation.injectInputEvent(event, true)) { "input rejected" }
    }

    private fun key(code: Int) {
        val down = SystemClock.uptimeMillis()
        inject(KeyEvent(down, down, KeyEvent.ACTION_DOWN, code, 0))
        inject(KeyEvent(down, SystemClock.uptimeMillis(), KeyEvent.ACTION_UP, code, 0))
    }

    private fun gesture(x: Int, y: Int, endX: Int, endY: Int) {
        val down = SystemClock.uptimeMillis()
        fun send(action: Int, px: Int, py: Int) {
            val event = MotionEvent.obtain(down, SystemClock.uptimeMillis(), action,
                px.toFloat(), py.toFloat(), 0)
            event.source = InputDevice.SOURCE_TOUCHSCREEN
            try {
                inject(event)
            } finally {
                event.recycle()
            }
        }
        send(MotionEvent.ACTION_DOWN, x, y)
        if (x != endX || y != endY) {
            for (i in 1..5) {
                SystemClock.sleep(8)
                send(MotionEvent.ACTION_MOVE, x + (endX - x) * i / 5, y + (endY - y) * i / 5)
            }
        }
        send(MotionEvent.ACTION_UP, endX, endY)
    }
}
