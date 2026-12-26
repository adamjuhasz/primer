package org.primer.book

import android.graphics.*
import android.os.Trace
import android.view.*
import primer.Event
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

    fun show(bitmap: Bitmap?, next: Mode) {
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
                if (event.actionMasked == MotionEvent.ACTION_UP && pointer.up(event.getPointerId(0))) performClick()
            }
        }
        return true
    }

    override fun performClick(): Boolean {
        super.performClick()
        host.act(Event.Tap)
        return true
    }

    override fun onDraw(canvas: Canvas) {
        Trace.beginSection("Primer.draw")
        try {
            val scale = max(width / 480f, height / 640f)
            canvas.save()
            canvas.translate((width - scale * 480) / 2, (height - scale * 640) / 2)
            canvas.scale(scale, scale)
            val page = image
            if (page != null) {
                bounds.set(0f, 0f, 480f, 640f)
                canvas.drawBitmap(page, null, bounds, brush)
            } else {
                canvas.drawColor(0xff182642.toInt())
                if (mode == Mode.END) night(canvas)
                if (mode == Mode.FALLBACK) {
                    brush.color = 0xff849cb4.toInt()
                    canvas.drawCircle(240f, 320f, 21f, brush)
                }
            }
            canvas.restore()
            host.drawn()
        } finally { Trace.endSection() }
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
