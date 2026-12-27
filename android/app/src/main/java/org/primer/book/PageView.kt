package org.primer.book

import android.animation.ValueAnimator
import android.graphics.*
import android.os.SystemClock
import android.os.Trace
import android.view.*
import primer.Mode
import primer.Pointer
import kotlin.math.*

internal class PageView(private val host: BookActivity) : View(host) {
    private val pointer = Pointer()
    private val slop = ViewConfiguration.get(host).scaledTouchSlop.toFloat() * 2
    private val brush = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val bounds = RectF()
    private var x0 = 0f
    private var y0 = 0f
    internal val dimensions get() = image?.let { it.width to it.height }
    private var image: Bitmap? = null
    private var mode = Mode.BOOT
    private var clickX = 240f
    private var clickY = 320f
    private var waiting = false
    private var cloud: PixelCloud? = null
    private var cloudStarted = 0L
    private var cloudDeadline = 0L
    private var framePending = false
    private var label = ""
    private var labelX = 0f
    private var labelY = 0f
    private var bubbleX = 0f
    private var bubbleY = 0f
    private var bubbleHalf = 0f
    private var baseline = 0f
    private val lettering = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        textSize = 32f
    }
    private val dismissLabel = Runnable {
        label = ""
        invalidate()
    }
    private val startCloud = Runnable {
        val page = image
        if (waiting && page != null && visiblePage() && ValueAnimator.areAnimatorsEnabled()) {
            val effect = cloud ?: PixelCloud().also { cloud = it }
            effect.sample(page)
            cloudStarted = SystemClock.uptimeMillis()
            invalidate()
        }
    }
    private val stopCloud = Runnable { setWaiting(false) }
    private val nextFrame = Runnable {
        framePending = false
        if (waiting && ValueAnimator.areAnimatorsEnabled() && SystemClock.uptimeMillis() < cloudDeadline) invalidate()
        else setWaiting(false)
    }

    private fun visiblePage() = mode == Mode.PAGE && image != null && isShown &&
        windowVisibility == VISIBLE && hasWindowFocus()

    fun setWaiting(waiting: Boolean) {
        if (waiting == this.waiting) return
        if (waiting && !visiblePage()) return
        this.waiting = waiting
        if (waiting) {
            hideLabel()
            cloudDeadline = SystemClock.uptimeMillis() + 24_500L
            postDelayed(stopCloud, 24_500L)
            if (ValueAnimator.areAnimatorsEnabled()) postDelayed(startCloud, 150L)
        } else {
            removeCallbacks(startCloud)
            removeCallbacks(nextFrame)
            removeCallbacks(stopCloud)
            framePending = false
            if (cloudStarted != 0L) {
                cloudStarted = 0L
                invalidate()
            }
        }
    }

    fun showLabel(label: String, x: Float, y: Float) {
        if (!visiblePage() || label.isBlank() || !x.isFinite() || !y.isFinite()) return
        val scale = max(width / 480f, height / 640f)
        if (scale <= 0f) return
        val roomX = width / (2f * scale) - 10f
        val roomY = height / (2f * scale) - 10f
        if (roomX < 38f || roomY < 64f) return
        removeCallbacks(dismissLabel)
        this.label = label
        labelX = x
        labelY = y
        lettering.textScaleX = 1f
        val length = lettering.measureText(label)
        lettering.textScaleX = min(1f, (2f * roomX - 42f) / max(length, 1f))
        bubbleHalf = min(roomX, max(38f, length * lettering.textScaleX / 2f + 21f))
        bubbleX = x.coerceIn(240f - (roomX - bubbleHalf), 240f + (roomX - bubbleHalf))
        val above = y - 88f >= 320f - roomY
        bubbleY = (if (above) y - 58f else y + 58f).coerceIn(349f - roomY, 291f + roomY)
        baseline = bubbleY - (lettering.ascent() + lettering.descent()) / 2f
        invalidate()
        postDelayed(dismissLabel, if (waiting) 1200L else 1800L)
    }

    private fun hideLabel() {
        if (label.isEmpty()) return
        removeCallbacks(dismissLabel)
        dismissLabel.run()
    }

    private fun clearEffects() {
        setWaiting(false)
        hideLabel()
    }

    override fun onWindowFocusChanged(hasWindowFocus: Boolean) {
        super.onWindowFocusChanged(hasWindowFocus)
        if (!hasWindowFocus) clearEffects()
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (!isVisible) clearEffects()
    }

    override fun onDetachedFromWindow() {
        clearEffects()
        cloud = null
        super.onDetachedFromWindow()
    }

    fun show(bitmap: Bitmap?, next: Mode) {
        if (bitmap !== image || next != mode) clearEffects()
        image = bitmap
        mode = next
        invalidate()
    }

    fun cancel() = pointer.cancel()

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val obscured = event.flags and (MotionEvent.FLAG_WINDOW_IS_OBSCURED or MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED) != 0
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                x0 = event.x
                y0 = event.y
                pointer.down(event.getPointerId(0))
                if (obscured) pointer.reject()
            }
            MotionEvent.ACTION_POINTER_DOWN, MotionEvent.ACTION_POINTER_UP -> pointer.reject()
            MotionEvent.ACTION_CANCEL -> cancel()
            MotionEvent.ACTION_MOVE, MotionEvent.ACTION_UP -> {
                if (event.pointerCount != 1 || hypot(event.x - x0, event.y - y0) > slop || obscured
                ) pointer.reject()
                if (event.actionMasked == MotionEvent.ACTION_UP && pointer.up(event.getPointerId(0))) {
                    val scale = max(width / 480f, height / 640f)
                    if (scale > 0 && event.x.isFinite() && event.y.isFinite()) {
                        clickX = (240f + (event.x - width / 2f) / scale).coerceIn(0f, 480f)
                        clickY = (320f + (event.y - height / 2f) / scale).coerceIn(0f, 640f)
                        performClick()
                    }
                }
            }
        }
        return true
    }

    override fun performClick(): Boolean {
        val x = clickX
        val y = clickY
        clickX = 240f
        clickY = 320f
        super.performClick()
        host.pageTap(x, y)
        return true
    }

    override fun onDraw(canvas: Canvas) {
        val animating = cloudStarted != 0L
        if (!animating) Trace.beginSection("Primer.draw")
        try {
            val scale = max(width / 480f, height / 640f)
            canvas.save()
            canvas.translate((width - scale * 480) / 2, (height - scale * 640) / 2)
            canvas.scale(scale, scale)
            val page = image
            if (page != null) {
                bounds.set(0f, 0f, 480f, 640f)
                if (animating) {
                    val now = SystemClock.uptimeMillis()
                    cloud?.draw(canvas, page, bounds, now - cloudStarted, cloudDeadline - now)
                    if (!framePending) {
                        framePending = true
                        postOnAnimationDelayed(nextFrame, 30L)
                    }
                } else {
                    canvas.drawBitmap(page, null, bounds, brush)
                }
                if (label.isNotEmpty()) drawLabel(canvas)
            } else {
                canvas.drawColor(0xff182642.toInt())
                if (mode == Mode.END) night(canvas)
                if (mode == Mode.FALLBACK) {
                    brush.color = 0xff849cb4.toInt()
                    canvas.drawCircle(240f, 320f, 21f, brush)
                }
            }
            canvas.restore()
            if (!animating) host.drawn()
        } finally { if (!animating) Trace.endSection() }
    }

    private fun drawLabel(canvas: Canvas) {
        val half = bubbleHalf
        val cx = bubbleX
        val cy = bubbleY
        val ink = 0xff132540.toInt()
        val paper = 0xfffff3d6.toInt()
        lettering.color = ink
        lettering.strokeWidth = 8f
        canvas.drawLine(cx, cy, labelX, labelY, lettering)
        canvas.drawCircle(labelX, labelY, 9f, lettering)
        canvas.drawRoundRect(cx - half, cy - 29f, cx + half, cy + 29f, 29f, 29f, lettering)
        lettering.color = paper
        lettering.strokeWidth = 3f
        canvas.drawLine(cx, cy, labelX, labelY, lettering)
        canvas.drawCircle(labelX, labelY, 5f, lettering)
        canvas.drawRoundRect(cx - half + 3f, cy - 26f, cx + half - 3f, cy + 26f, 26f, 26f, lettering)
        lettering.color = ink
        canvas.drawText(label, cx, baseline, lettering)
    }

    private fun night(c: Canvas) {
        fun disc(x: Float, y: Float, r: Float, color: Int) {
            brush.color = color
            c.drawCircle(x, y, r, brush)
        }
        val gold = 0xffffdfa0.toInt()
        for (i in 1..29) disc((i * 137 % 480).toFloat(), (i * i * 17 % 353 + 12).toFloat(), (i % 3 + 1).toFloat(), gold)
        disc(240f, 226f, 79f, gold)
        disc(275f, 194f, 72f, 0xff182642.toInt())
        disc(355f, 888f, 498f, 0xff315a67.toInt())
        disc(32f, 930f, 482f, 0xff244654.toInt())
        disc(385f, 1100f, 570f, 0xff112e40.toInt())
        brush.color = gold
        brush.textAlign = Paint.Align.CENTER
        brush.textSize = 34f
        brush.typeface = Typeface.SERIF
        c.drawText("The end", 240f, 467f, brush)
    }
}
