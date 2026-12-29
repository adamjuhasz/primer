package org.primer.lightlab

import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import android.view.View

/** Foreground only. The camera can block on close, so the gauge gets its own looper. */
internal class BurstSession(
    private val view: View,
    private val allowed: () -> Boolean,
    private val gauge: () -> Gauge,
    private val display: (Long, Boolean) -> Unit,
    private val finish: (BurstFiles) -> Unit,
    private val fail: (String) -> Unit
) {
    private val main = Handler(Looper.getMainLooper())
    private val worker = HandlerThread("LightLabGauge")
    private lateinit var samples: Handler
    private val trace = BurstTrace()
    private var start = 0L
    private var meter: Meter? = null
    private var active = false
    @Volatile private var stopped = false
    private fun now() = SystemClock.elapsedRealtime() - start

    fun begin() {
        check(view.isHardwareAccelerated && allowed())
        worker.start()
        samples = Handler(worker.looper)
        val initial = gauge()
        start = SystemClock.elapsedRealtime()
        trace.sample(0, initial)
        samples.postDelayed(read, BurstPlan.SAMPLE)
        update()
        for (block in 1..BurstPlan.COUNT) {
            val target = BurstPlan.at(block)
            // Commit the visible camera warning before the scheduled open.
            at(target - 800) {
                check(!active && meter == null && trace.hasClosed(block - 1))
                active = true
                view.viewTreeObserver.registerFrameCommitCallback {
                    if (!stopped) at(target) { open(block) }
                }
                display(now(), true)
                view.invalidate()
            }
            at(target + BurstPlan.ON + 5_000) {
                if (active || !trace.hasClosed(block)) fail("Close check failed")
            }
        }
    }

    private fun at(deadline: Long, action: () -> Unit) {
        main.postDelayed({
            if (stopped) return@postDelayed
            if (!allowed()) return@postDelayed fail("Access interrupted")
            try {
                if (now() < deadline) at(deadline, action) else action()
            } catch (_: Exception) { fail("Timing check failed") }
        }, maxOf(0L, deadline - now()))
    }

    private fun open(block: Int) {
        check(active && meter == null && gauge().plug == 0)
        val request = now()
        trace.event(request, block, "request")
        at(request + BurstPlan.ON) {
            trace.event(now(), block, "close")
            checkNotNull(meter).close()
            meter = null
        }
        val next = Meter(view.context, { !stopped && active && allowed() }, fail, { event ->
            if (!stopped) {
                try {
                    trace.event(now(), block, event)
                    if (event == "closed") {
                        active = false
                        display(now(), false)
                    }
                } catch (_: Exception) { fail("Camera timing failed") }
            }
        }, trace::light)
        meter = next
        next.open()
    }

    private fun update() {
        val ms = now()
        display(ms, active)
        if (ms < BurstPlan.DURATION) at((ms / 1000 + 1) * 1000) { update() }
    }

    private val read = object : Runnable {
        override fun run() {
            if (stopped) return
            try {
                val reading = gauge()
                val ms = now()
                trace.sample(ms, reading)
                if (ms >= BurstPlan.DURATION) {
                    val files = trace.finish()
                    main.post { if (!stopped) finish(files) }
                    return
                }
                val next = (ms / BurstPlan.SAMPLE + 1) * BurstPlan.SAMPLE
                samples.postDelayed(this, maxOf(1L, next - now()))
            } catch (e: Exception) {
                val reason = (e as? TrialFailure)?.reason ?: "Gauge check failed"
                main.post { if (!stopped) fail(reason) }
            }
        }
    }

    fun close() {
        stopped = true
        main.removeCallbacksAndMessages(null)
        if (::samples.isInitialized) samples.removeCallbacksAndMessages(null)
        worker.quitSafely()
        meter?.close()
        meter = null
    }
}
