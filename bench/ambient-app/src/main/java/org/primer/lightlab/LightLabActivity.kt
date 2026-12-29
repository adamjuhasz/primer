package org.primer.lightlab

import android.Manifest
import android.app.Activity
import android.app.AppOpsManager
import android.app.KeyguardManager
import android.content.*
import android.content.pm.PackageManager
import android.graphics.*
import android.os.*
import android.util.AtomicFile
import android.view.*
import java.io.File

class LightLabActivity : Activity() {
    private lateinit var panel: Panel
    private val power by lazy { checkNotNull(getSystemService(PowerManager::class.java)) }
    private val battery by lazy { checkNotNull(getSystemService(BatteryManager::class.java)) }
    private val lock by lazy { checkNotNull(getSystemService(KeyguardManager::class.java)) }
    private val ops by lazy { checkNotNull(getSystemService(AppOpsManager::class.java)) }
    private var fullBrightness = false
    private val output get() = AtomicFile(File(filesDir, if (fullBrightness) "ambient-100.csv" else "ambient.csv"))
    private val main = Handler(Looper.getMainLooper())
    private var resumed = false
    private var trial: Trial? = null
    private var meter: Meter? = null
    @Volatile private var health: Intent? = null
    private var burst: BurstSession? = null
    private val privacy = AppOpsManager.OnOpChangedListener { _, _ ->
        main.post { stop("Camera access changed") }
    }
    private val status = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                Intent.ACTION_BATTERY_CHANGED -> health = intent
                Intent.ACTION_SCREEN_OFF -> stop("Screen off")
            }
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        panel = Panel()
        setContentView(panel)
    }

    override fun onResume() {
        super.onResume()
        resumed = true
    }

    override fun onPause() {
        resumed = false
        stop("Test interrupted")
        super.onPause()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!hasFocus) stop("Focus lost")
    }

    @Suppress("DEPRECATION")
    private fun allowed() = runCatching {
        resumed && hasWindowFocus() && !isFinishing && !isDestroyed && !isInMultiWindowMode &&
            panel.isShown && panel.windowVisibility == View.VISIBLE && power.isInteractive &&
            !lock.isKeyguardLocked && !lock.isDeviceLocked &&
            checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED &&
            ops.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_CAMERA, applicationInfo.uid, packageName) ==
                AppOpsManager.MODE_ALLOWED
    }.getOrDefault(false)

    private fun newMeter() = Meter(this, { trial?.camera == true && allowed() }, ::stop)

    private fun start(full: Boolean) {
        if (BuildConfig.BURST && (full || listOf("burst.csv", "events.csv").any { File(filesDir, it).exists() }))
            return panel.message("Collect previous CSV")
        fullBrightness = full
        if (!allowed()) return panel.message("Check camera permission")
        if (output.baseFile.exists()) return panel.message("Collect previous CSV")
        if (BuildConfig.HAL_DIGEST.isEmpty()) return panel.message("Build disabled")
        if (runCatching { newMeter().checkTarget() }.isFailure) return panel.message("HAL check failed")
        trial = Trial(SystemClock.elapsedRealtime(), checkFirst = !full)
        try {
            val filter = IntentFilter(Intent.ACTION_BATTERY_CHANGED).apply { addAction(Intent.ACTION_SCREEN_OFF) }
            health = if (Build.VERSION.SDK_INT >= 33) registerReceiver(status, filter, RECEIVER_NOT_EXPORTED)
                else registerReceiver(status, filter)
            ops.startWatchingMode(AppOpsManager.OPSTR_CAMERA, packageName, privacy)
            panel.keepScreenOn = true
            window.attributes = window.attributes.apply { screenBrightness = if (full) 1f else 0.5f }
            main.post(sample)
        } catch (_: Exception) { stop("Start failed") }
    }

    private fun stop(message: String) {
        if (trial == null) return
        trial = null
        main.removeCallbacks(sample)
        burst?.close()
        burst = null
        meter?.close()
        meter = null
        runCatching { ops.stopWatchingMode(privacy) }
        runCatching { unregisterReceiver(status) }
        panel.keepScreenOn = false
        window.attributes = window.attributes.apply {
            screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
        }
        panel.message(message)
    }

    private fun gauge(): Gauge {
        val info = checkNotNull(health)
        return Gauge(battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW),
            battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CHARGE_COUNTER),
            info.getIntExtra(BatteryManager.EXTRA_VOLTAGE, -1),
            info.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1),
            info.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1),
            info.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), power.currentThermalStatus)
    }

    private fun save(file: AtomicFile, csv: String) {
        val stream = file.startWrite()
        try {
            stream.write(csv.toByteArray())
            file.finishWrite(stream)
        } catch (error: Exception) {
            file.failWrite(stream)
            throw error
        }
    }

    private fun finishBurst(files: BurstFiles) {
        try {
            save(AtomicFile(File(filesDir, "events.csv")), files.events)
            save(AtomicFile(File(filesDir, "burst.csv")), files.readings)
            stop("Done · Reconnect USB")
        } catch (_: Exception) { stop("Saving failed") }
    }

    private val sample = object : Runnable {
        override fun run() {
            val run = trial ?: return
            if (!allowed()) return stop("Access interrupted")
            try {
                val now = SystemClock.elapsedRealtime()
                val old = run.block
                run.tick(now, gauge(), meter?.take(now, old == PROBE))
                if (BuildConfig.BURST && run.block == 0) {
                    check(old == -1 && meter == null && burst == null)
                    burst = BurstSession(panel, ::allowed, ::gauge, panel::burstDisplay, ::finishBurst, ::stop)
                    checkNotNull(burst).begin()
                    return
                }
                if (run.complete) {
                    save(output, run.result())
                    return stop(if (!fullBrightness && !File(filesDir, "ambient-100.csv").exists())
                        "Stay unplugged · Start 100%" else "Done · Reconnect USB")
                }
                if (old != run.block) {
                    if (!run.camera) {
                        meter?.close()
                        meter = null
                    } else if (meter == null) {
                        check(panel.isHardwareAccelerated)
                        val next = newMeter()
                        meter = next
                        // The active indicator must reach the display before requesting any stream.
                        panel.viewTreeObserver.registerFrameCommitCallback {
                            if (trial === run && meter === next) {
                                try { next.open() } catch (_: Exception) { stop("Open failed") }
                            }
                        }
                    }
                }
                panel.update(run.block, ((run.remaining(now) + 999) / 1000).toInt())
                main.postDelayed(this, 200)
            } catch (failure: TrialFailure) {
                stop(failure.reason)
            } catch (_: Exception) { stop("Test stopped · Check setup") }
        }
    }

    private inner class Panel : View(this@LightLabActivity) {
        private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { textAlign = Paint.Align.CENTER }
        private val button = RectF(54f, 507f, 426f, 596f)
        private val half = RectF(25f, 507f, 230f, 596f)
        private val full = RectF(250f, 507f, 455f, 596f)
        private val content = RectF()
        private var message = "Supervised test"
        private var block = -2
        private var seconds = 0
        private var burstActive = false
        private var armed: RectF? = null

        init {
            filterTouchesWhenObscured = true
            isClickable = true
            isSoundEffectsEnabled = false
            setOnApplyWindowInsetsListener { _, insets ->
                val safe = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                content.set(safe.left.toFloat(), safe.top.toFloat(), safe.right.toFloat(), safe.bottom.toFloat())
                invalidate()
                insets
            }
        }

        fun message(value: String) {
            android.util.Log.i("PrimerLightLab", value)
            message = value
            block = -2
            armed = null
            invalidate()
        }

        fun update(id: Int, remaining: Int) {
            if (block == id && seconds == remaining) return
            if (block != id) android.util.Log.i("PrimerLightLab", when (id) {
                PROBE -> "Checking covered meter"
                -1 -> "Ready for unplug"
                else -> "Running block ${id + 1}"
            })
            block = id
            seconds = remaining
            invalidate()
        }

        fun burstDisplay(ms: Long, active: Boolean) {
            burstActive = active
            block = BurstPlan.block(ms)
            seconds = ((BurstPlan.DURATION - ms).coerceAtLeast(0L) + 999L).div(1000L).toInt()
            invalidate()
        }

        private fun scale() = minOf((width - content.left - content.right) / 480f,
            (height - content.top - content.bottom) / 640f)
        private fun leftEdge(s: Float) = (width + content.left - content.right - 480 * s) / 2
        private fun topEdge(s: Float) = (height + content.top - content.bottom - 640 * s) / 2

        override fun onVisibilityAggregated(isVisible: Boolean) {
            super.onVisibilityAggregated(isVisible)
            if (!isVisible) stop("Screen hidden")
        }

        override fun onFilterTouchEventForSecurity(event: MotionEvent): Boolean {
            if (event.flags and (MotionEvent.FLAG_WINDOW_IS_OBSCURED or
                    MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED) != 0) {
                armed = null
                stop("Screen obscured")
                return false
            }
            return super.onFilterTouchEventForSecurity(event)
        }

        override fun onTouchEvent(event: MotionEvent): Boolean {
            val s = scale()
            val x = (event.x - leftEdge(s)) / s
            val y = (event.y - topEdge(s)) / s
            val target = when {
                event.pointerCount != 1 -> null
                trial != null || BuildConfig.BURST -> button.takeIf { it.contains(x, y) }
                half.contains(x, y) -> half
                full.contains(x, y) -> full
                else -> null
            }
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> armed = target
                MotionEvent.ACTION_UP -> {
                    if (armed != null && armed === target) performClick()
                    armed = null
                }
                MotionEvent.ACTION_MOVE -> if (armed !== target) armed = null
                else -> armed = null
            }
            return true
        }

        override fun performClick(): Boolean {
            super.performClick()
            if (trial != null) stop("Cancelled") else start(armed === full)
            return true
        }

        override fun onDraw(canvas: Canvas) {
            canvas.drawColor(0xff101c2b.toInt())
            val s = scale()
            canvas.save()
            canvas.translate(leftEdge(s), topEdge(s))
            canvas.scale(s, s)
            val active = if (burst != null) burstActive else block == PROBE || schedule.getOrNull(block)?.camera == true
            val accent = if (active) 0xffffc573.toInt() else 0xff8be4de.toInt()
            fun line(text: String, y: Float, size: Float, color: Int = Color.WHITE) {
                paint.color = color
                paint.textSize = size
                canvas.drawText(text, 240f, y, paint)
            }
            val title = if (trial == null) "PRIMER  /  LIGHT LAB"
                else if (fullBrightness) "LIGHT LAB  /  DISPLAY 100%" else "LIGHT LAB  /  DISPLAY 50%"
            line(title, 48f, 21f)
            line(if (active) "CAMERA ACTIVE" else "CAMERA OFF", 114f, 39f, accent)
            if (burst != null) {
                line(if (block == 0) "Settling" else "Cycle $block of ${BurstPlan.COUNT}", 190f, 30f)
                line("${seconds / 60}:${(seconds % 60).toString().padStart(2, '0')}", 290f, 76f)
                line("Leave unplugged", 358f, 29f)
                line("Keep cover and light steady", 418f, 24f)
                line("Reconnect when done", 461f, 23f, accent)
            } else if (trial != null && block != -2) {
                val current = prompt(block, seconds)
                line(current.title, 186f, 28f)
                line("${current.seconds} s", 283f, 76f)
                line(current.instruction, 349f, 29f)
                line("Keep diffuse cover in place", 414f, 25f)
                val hint = when {
                    block == PROBE -> "Wait for unplug prompt"
                    BuildConfig.BURST -> "Starts when unplugged"
                    block > 0 && seconds > 10 -> "Next · Hold for 10 seconds"
                    else -> schedule.getOrNull(block + 1)?.let { "Next · ${it.preview}" } ?: "Last block"
                }
                line(hint, 461f, 23f, accent)
            } else {
                line(message, 195f, 29f, accent)
                line("Keep a diffuse cover over", 260f, 27f)
                line("both openings throughout.", 295f, 27f)
                line(if (BuildConfig.BURST) "Steady room light" else "Add your hand for DARK.", 349f, 27f)
                line("No preview or saved images.", 415f, 24f)
                line(if (BuildConfig.BURST) "25 min 30 s · 50% brightness" else
                    "10 × 20 s · Choose display brightness", 453f, 22f)
            }
            // Keep the large colored control identical in every camera-on and camera-off block.
            paint.color = 0xff8be4de.toInt()
            if (trial != null || BuildConfig.BURST) {
                canvas.drawRoundRect(button, 30f, 30f, paint)
                line(if (trial == null) "Start bursts" else "Cancel", 563f, 32f, 0xff101c2b.toInt())
            } else {
                canvas.drawRoundRect(half, 30f, 30f, paint)
                canvas.drawRoundRect(full, 30f, 30f, paint)
                paint.color = 0xff101c2b.toInt()
                paint.textSize = 28f
                canvas.drawText("Start 50%", half.centerX(), 562f, paint)
                canvas.drawText("Start 100%", full.centerX(), 562f, paint)
            }
            canvas.restore()
        }
    }
}
