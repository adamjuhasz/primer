package org.primer.book

import android.content.*
import android.graphics.*
import android.os.*
import android.view.*
import java.util.Random

/** Temporary measurement overlay for a supervised test build only. Outside every app source set. */
internal class SwirlTrial(private val host: BookActivity, private val pilot: Boolean) : View(host) {
    companion object {
        @Volatile var status = "idle"
        @Volatile var active = false
        const val DATA = "swirl-battery.csv"
        private const val TURN = TurnSwirl.MIN_MS
        private const val RETURN_AT = TURN - TurnSwirl.RETURN_MS
    }

    private val battery = checkNotNull(context.getSystemService(BatteryManager::class.java))
    private val power = checkNotNull(context.getSystemService(PowerManager::class.java))
    private val old = LegacyPixelCloud()
    private val new = PixelCloud()
    private val area = RectF(0f, 0f, 480f, 640f)
    private val pages = listOf("start.png", "end.png").map { name ->
        context.assets.open(name).use { checkNotNull(BitmapFactory.decodeStream(it)) }
    }
    private val label = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textSize = 30f; color = Color.WHITE; textAlign = Paint.Align.CENTER
    }
    private val schedule = if (pilot) listOf("old", "new") else
        listOf("warm", "static") + "ABBABAAB".flatMap {
            if (it == 'A') listOf("old", "new") else listOf("new", "old")
        } + "static"
    private val period = if (pilot) 4000L else 20_000L
    private val start = SystemClock.elapsedRealtime()
    private var timestamp = 0L
    private var lastTurn = -1
    private var mode = ""
    private var message = if (pilot) "Checking gauge" else "Unplug USB to begin"
    private var complete = false
    @Volatile private var stopped = false
    @Volatile private var frames = 0
    @Volatile private var health: Intent? = null
    private val out = context.cacheDir.resolve(DATA)
    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) { health = intent }
    }
    private val next = Runnable { if (!stopped) invalidate() }
    private val timer = Handler(Looper.getMainLooper())
    private val worker = HandlerThread("Gauge", Process.THREAD_PRIORITY_BACKGROUND)
    private val log = StringBuilder("ms,block,mode,frames,ua,uah,mv,temp,plug,level,thermal\n")
    private val random = Random(8734)
    private var block = -1
    private var blockStart = 0L

    fun arm() {
        check(!active && host.activeReader() && host.lockedAndAwake())
        check(pages.all { it.width == 480 && it.height == 640 })
        check(!out.exists())
        health = context.registerReceiver(receiver, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        active = true
        keepScreenOn = true
        isClickable = true
        status = "waiting"
        host.addContentView(this, ViewGroup.LayoutParams(-1, -1))
        worker.start()
        val sampler = Handler(worker.looper)
        sampler.post(object : Runnable {
            override fun run() {
                if (stopped) return
                try {
                    if (sample()) sampler.postDelayed(this, 114L + random.nextInt(69))
                } catch (_: Exception) {
                    timer.post { finish("gauge-error") }
                }
            }
        })
        timer.post(object : Runnable {
            override fun run() {
                if (stopped) return
                if (!host.activeReader() || !isShown || width != 480 || height != 640 ||
                    !isHardwareAccelerated || !power.isInteractive ||
                    SystemClock.elapsedRealtime() - start > 600_000L) {
                    finish("interrupted")
                } else timer.postDelayed(this, 1000)
            }
        })
    }

    private fun sample(): Boolean {
        val info = checkNotNull(health)
        val plug = info.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1)
        val temp = info.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1)
        val level = info.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val mv = info.getIntExtra(BatteryManager.EXTRA_VOLTAGE, -1)
        val thermal = power.currentThermalStatus
        val ua = battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW)
        val ms = SystemClock.elapsedRealtime() - start
        val uah = battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CHARGE_COUNTER)
        check(ua != Int.MIN_VALUE && mv in 3000..4800 && level >= 30 &&
            temp in 50..405 && thermal < PowerManager.THERMAL_STATUS_MODERATE && plug >= 0)
        if (!pilot && plug != 0) {
            if (block >= 0 || ms > 180_000L) {
                timer.post { finish(if (block >= 0) "reconnected-early" else "timeout") }
                return false
            }
            status = "waiting ua=$ua uah=$uah mv=$mv plug=$plug"
            return true
        }
        fun row(count: Int) {
            log.append("$ms,$block,${schedule[block]},$count,$ua,$uah,$mv,$temp,$plug,$level,$thermal\n")
        }
        if (block >= 0) row(frames)
        if (block == -1 || ms >= blockStart + period) {
            block++
            if (block == schedule.size) {
                out.writeText(log.toString())
                timer.post { finish("complete") }
                return false
            }
            blockStart = ms
            val name = schedule[block]
            status = "$block-$name"
            timer.post {
                if (!stopped) {
                    removeCallbacks(next)
                    mode = name
                    timestamp = SystemClock.uptimeMillis()
                    lastTurn = -1
                    frames = 0
                    invalidate()
                }
            }
            row(0)
        }
        return true
    }

    private fun finish(reason: String) {
        if (stopped) return
        stopped = true
        status = reason
        worker.quitSafely()
        timer.removeCallbacksAndMessages(null)
        removeCallbacks(next)
        context.unregisterReceiver(receiver)
        keepScreenOn = false
        complete = reason == "complete" && !pilot
        mode = ""
        message = if (complete) "Done. Reconnect USB" else "Test finished"
        invalidate()
        timer.postDelayed({
            (parent as? ViewGroup)?.removeView(this)
            active = false
        }, if (complete) 20_000L else 200L)
    }

    override fun onDetachedFromWindow() {
        finish("detached")
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        if (mode.isEmpty()) {
            canvas.drawColor(0xff101e38.toInt())
            canvas.drawText(message, 240f, 330f, label)
            return
        }
        if (mode == "static") {
            canvas.drawBitmap(pages[0], null, area, null)
            frames++
            return
        }
        val elapsed = SystemClock.uptimeMillis() - timestamp
        val turn = (elapsed / TURN).toInt().coerceAtMost((period / TURN).toInt() - 1)
        val t = (elapsed - turn * TURN).coerceAtMost(TURN)
        val source = pages[turn % 2]
        val target = pages[1 - turn % 2]
        val legacy = mode == "old" || (mode == "warm" && turn % 2 == 0)
        if (lastTurn != turn) {
            lastTurn = turn
            if (legacy) old.sample(source) else new.sample(source)
        }
        val returning = !legacy && t >= RETURN_AT
        if (elapsed >= period) canvas.drawBitmap(target, null, area, null)
        else if (legacy) old.draw(canvas, source, area, t, 24_500L - t)
        else {
            if (returning) new.arrive(target, RETURN_AT)
            new.draw(canvas, if (returning) target else source, area, t, 24_500L - t)
        }
        frames++
        removeCallbacks(next)
        if (elapsed < period) {
            if (returning) postOnAnimation(next) else postOnAnimationDelayed(next, 30L)
        }
    }
}
