package org.primer.book

import android.content.ComponentCallbacks2
import android.os.Bundle
import android.os.Debug
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.FrameMetrics
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.Window
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.UiDevice
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import primer.Event
import primer.Mode
import kotlin.random.Random

class ReplayTest {
    private val runner = InstrumentationRegistry.getInstrumentation()
    private val device = UiDevice.getInstance(runner)
    private val cacheLimit = 12 * 1024 * 1024
    private var peakBytes = 0
    private var peakQueue = 0

    private fun report(text: String) {
        runner.sendStatus(2, Bundle().apply { putString("stream", "\nPrimer replay $text\n") })
    }

    private fun ActivityScenario<BookActivity>.await(description: String, ready: (BookActivity) -> Boolean) {
        val deadline = SystemClock.uptimeMillis() + 10_000
        var done = false
        var last = ""
        do {
            onActivity { activity ->
                last = activity.reader.toString()
                done = ready(activity)
            }
            if (done) return
            SystemClock.sleep(10)
        } while (SystemClock.uptimeMillis() < deadline)
        throw AssertionError("Timed out waiting for $description: $last")
    }

    private fun ActivityScenario<BookActivity>.ready() {
        await("visible 100-page book") {
            it.hasWindowFocus() && it.reader.count == 100 && it.draws > 0 &&
                (it.reader.ready || it.reader.mode == Mode.END)
        }
        onActivity { checkSurface(it) }
    }

    private fun checkSurface(activity: BookActivity) {
        assertTrue("Missing window focus", activity.hasWindowFocus())
        assertEquals(100, activity.reader.count)
        assertTrue(activity.reader.index in 0..100)
        if (activity.reader.mode == Mode.END) {
            assertEquals(100, activity.reader.index)
            assertEquals(null, activity.displayedDimensions)
        } else {
            assertEquals(Mode.PAGE, activity.reader.mode)
            assertTrue(activity.reader.ready)
            assertEquals(480 to 640, activity.displayedDimensions)
        }
        peakBytes = maxOf(peakBytes, activity.cachedBytes)
        peakQueue = maxOf(peakQueue, activity.queued)
        assertTrue("Cache limit", peakBytes <= cacheLimit)
        assertTrue("Queue limit", peakQueue <= 1)
    }

    private fun ActivityScenario<BookActivity>.step(
        next: Int,
        action: (BookActivity) -> Unit,
    ): Long {
        var before = 0L
        var started = 0L
        var accepted = 0L
        onActivity {
            before = it.draws
            accepted = it.reader.accepted
            started = SystemClock.elapsedRealtimeNanos()
            action(it)
        }
        await("page $next after accepted input") {
            it.draws > before && it.reader.index == next && (it.reader.ready || it.reader.mode == Mode.END)
        }
        var nanos = 0L
        onActivity {
            assertEquals(accepted + 1, it.reader.accepted)
            checkSurface(it)
            nanos = it.lastDrawNanos - started
            assertTrue("Nonpositive input-to-draw interval", nanos > 0)
        }
        SystemClock.sleep(110)
        return nanos
    }

    private fun BookActivity.key(code: Int) {
        dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, code))
        assertTrue(dispatchKeyEvent(KeyEvent(KeyEvent.ACTION_UP, code)))
    }

    private fun BookActivity.gesture(vararg actions: Int) {
        val down = SystemClock.uptimeMillis()
        val properties = Array(2) { id -> MotionEvent.PointerProperties().apply {
            this.id = id
            toolType = MotionEvent.TOOL_TYPE_FINGER
        } }
        val positions = Array(2) { id -> MotionEvent.PointerCoords().apply {
            x = 240f + id * 20
            y = 320f
            pressure = 1f
            size = 1f
        } }
        for (action in actions) {
            val pointers = if (action == MotionEvent.ACTION_POINTER_DOWN || action == MotionEvent.ACTION_POINTER_UP) 2 else 1
            val event = MotionEvent.obtain(
                down, SystemClock.uptimeMillis(), action or ((pointers - 1) shl MotionEvent.ACTION_POINTER_INDEX_SHIFT),
                pointers, properties, positions, 0, 0, 1f, 1f, 0, 0, android.view.InputDevice.SOURCE_TOUCHSCREEN, 0,
            )
            try {
                val handled = dispatchTouchEvent(event)
                if (action != MotionEvent.ACTION_UP) assertTrue(handled)
            } finally {
                event.recycle()
            }
        }
    }

    @Test fun verticalWheel() {
        ActivityScenario.launch(BookActivity::class.java).use { scenario ->
            scenario.ready()
            scenario.onActivity {
                assertEquals(0, it.reader.index)
                it.key(KeyEvent.KEYCODE_DPAD_UP)
                assertEquals(0, it.reader.index)
                assertEquals(null, Edition.key(KeyEvent.KEYCODE_POWER))
                assertEquals(null, Edition.key(KeyEvent.KEYCODE_VOLUME_UP))
                assertEquals(null, Edition.key(KeyEvent.KEYCODE_APP_SWITCH))
            }
            for (i in 1..10) scenario.step(i) { it.key(KeyEvent.KEYCODE_DPAD_DOWN) }
            for (i in 9 downTo 0) scenario.step(i) { it.key(KeyEvent.KEYCODE_DPAD_UP) }
            scenario.onActivity {
                assertEquals(20L, it.reader.accepted)
                assertEquals(0, it.reader.index)
            }
            report("simulated vertical wheel down=10 up=10 index=0")
        }
    }

    @Suppress("DEPRECATION")
    @Test fun playback() {
        ActivityScenario.launch(BookActivity::class.java).use { scenario ->
            scenario.ready()
            assertEquals(480, device.displayWidth)
            assertEquals(640, device.displayHeight)
            scenario.onActivity { assertEquals(0, it.reader.index) }
            assertTrue(device.click(240, 320))
            scenario.await("UIAutomator tap") { it.reader.index == 1 && it.reader.ready }
            scenario.onActivity { checkSurface(it) }
            assertEquals(runner.targetContext.packageName, device.currentPackageName)
            SystemClock.sleep(110)
            scenario.step(0) { it.key(KeyEvent.KEYCODE_DPAD_LEFT) }
            scenario.step(1) { it.key(KeyEvent.KEYCODE_DPAD_RIGHT) }

            scenario.onActivity {
                val before = it.reader.accepted
                it.gesture(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_CANCEL, MotionEvent.ACTION_UP)
                it.gesture(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN,
                    MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_UP)
                assertEquals(before, it.reader.accepted)
                val trims = it.reader.trims
                it.onTrimMemory(ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW)
                assertEquals(trims + 1, it.reader.trims)
                assertTrue(it.cachedBytes <= 480 * 640 * 4)
            }
            scenario.moveToState(Lifecycle.State.STARTED)
            scenario.onActivity { assertEquals(Mode.ASLEEP, it.reader.mode) }
            scenario.moveToState(Lifecycle.State.RESUMED)
            scenario.ready()
            scenario.onActivity { assertEquals(1, it.reader.index) }
            val random = Random(73)
            for (page in 2..100) {
                scenario.step(page) { activity ->
                    repeat(11) {
                        if (random.nextBoolean()) {
                            activity.gesture(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_CANCEL)
                        } else {
                            activity.gesture(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN,
                                MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_UP)
                        }
                    }
                    activity.gesture(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)
                }
            }
            // Random forward-only input at the terminal boundary cannot wrap.
            scenario.onActivity {
                val ending = it.reader
                repeat(1_000) { _ ->
                    it.act(if (random.nextBoolean()) Event.Tap else Event.WheelNext)
                }
                it.gesture(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)
                assertEquals(ending.accepted, it.reader.accepted)
                assertEquals(ending.coalesced + 1_001, it.reader.coalesced)
                assertEquals(102L, it.reader.accepted)
                checkSurface(it)
                report("playback pages=100 ending=100 canceled=1089 accepted=${it.reader.accepted} coalesced=${it.reader.coalesced} peakBytes=$peakBytes peakQueue=$peakQueue")
            }
            assertEquals(runner.targetContext.packageName, device.currentPackageName)
        }
    }

    private fun summarize(name: String, nanos: List<Long>) {
        assertTrue("$name samples missing", nanos.isNotEmpty())
        val sorted = nanos.sorted()
        fun percentile(p: Int) = sorted[(p * sorted.size + 99) / 100 - 1] / 1_000
        report("$name n=${sorted.size} p50us=${percentile(50)} p95us=${percentile(95)} p99us=${percentile(99)}")
        report("${name}_us=${nanos.joinToString(",") { (it / 1_000).toString() }}")
    }

    private fun snapshot(label: String) {
        val heap = Runtime.getRuntime()
        report("$label pssKiB=${Debug.getPss()} heapBytes=${heap.totalMemory() - heap.freeMemory()} nativeBytes=${Debug.getNativeHeapAllocatedSize()} threads=${Thread.getAllStackTraces().size}")
    }

    @Test fun warm() {
        ActivityScenario.launch(BookActivity::class.java).use { scenario ->
            scenario.ready()
            val frames = mutableListOf<Long>()
            var dropped = 0
            val listener = Window.OnFrameMetricsAvailableListener { _, metrics, count ->
                val duration = metrics.getMetric(FrameMetrics.TOTAL_DURATION)
                if (duration >= 0) frames.add(duration)
                dropped += count
            }
            var start = 0
            scenario.onActivity {
                start = it.reader.index
                it.window.addOnFrameMetricsAvailableListener(listener, Handler(Looper.getMainLooper()))
            }
            val other = if (start == 0) 1 else start - 1
            val durations = mutableListOf<Long>()
            try {
                snapshot("start")
                repeat(200) { index ->
                    val page = if (index % 2 == 0) other else start
                    durations.add(scenario.step(page) {
                        it.act(if (page > it.reader.index) Event.WheelNext else Event.WheelPrevious)
                    })
                    if (index == 99) snapshot("midpoint")
                }
                SystemClock.sleep(400)
                var idleDraws = 0L
                var idleBytes = 0
                scenario.onActivity {
                    idleDraws = it.draws
                    idleBytes = it.cachedBytes
                    assertEquals(0, it.queued)
                }
                SystemClock.sleep(1_000)
                scenario.onActivity {
                    assertEquals(idleDraws, it.draws)
                    assertEquals(idleBytes, it.cachedBytes)
                    assertEquals(0, it.queued)
                    assertEquals(start, it.reader.index)
                    checkSurface(it)
                }
            } finally {
                scenario.onActivity { it.window.removeOnFrameMetricsAvailableListener(listener) }
            }
            snapshot("end")
            report("warm start=$start idleMs=1000 peakBytes=$peakBytes peakQueue=$peakQueue droppedFrameReports=$dropped")
            summarize("input_to_draw", durations)
            summarize("frame_total", frames)
        }
    }
}
