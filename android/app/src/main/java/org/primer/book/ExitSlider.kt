package org.primer.book

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Typeface
import android.view.MotionEvent
import android.view.View
import primer.ExitGesture

/** One overlay in the existing locked window. No separate activity or exported unlock intent. */
internal class ExitSlider(private val view: View) {
    private val state = ExitGesture()
    val visible get() = state.visible
    private val timeout = Runnable { cancel() }
    private val ink = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        textAlign = Paint.Align.CENTER
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    private val arrow = Path().apply {
        moveTo(-5f, -13f)
        lineTo(8f, 0f)
        lineTo(-5f, 13f)
    }

    fun cancel(): Boolean {
        val shown = state.visible
        state.cancel()
        view.removeCallbacks(timeout)
        if (shown) view.invalidate()
        return shown
    }

    fun touch(event: MotionEvent, obscured: Boolean, unlock: () -> Unit): Boolean {
        val showing = state.visible
        if (obscured || event.pointerCount != 1 || event.actionMasked == MotionEvent.ACTION_CANCEL ||
            event.actionMasked == MotionEvent.ACTION_POINTER_UP || view.width == 0 || view.height == 0) {
            cancel()
            return showing
        }
        val id = event.getPointerId(0)
        val sx = 480f / view.width
        val sy = 640f / view.height
        val x = event.x * sx
        val y = event.y * sy
        val time = event.eventTime
        for (i in 0 until event.historySize) {
            state.move(id, event.getHistoricalX(i) * sx, event.getHistoricalY(i) * sy,
                event.getHistoricalEventTime(i))
        }
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> state.down(id, x, y, time)
            MotionEvent.ACTION_MOVE -> state.move(id, x, y, time)
            MotionEvent.ACTION_UP -> if (state.up(id, x, y, time)) unlock()
        }
        if (!showing && state.visible) view.postDelayed(timeout, ExitGesture.TIMEOUT)
        if (showing && !state.visible) view.removeCallbacks(timeout)
        if (showing || state.visible) view.invalidate()
        return showing || state.visible
    }

    fun draw(canvas: Canvas) {
        if (!state.visible) return
        val progress = state.progress
        val cx = ExitGesture.START + progress * (ExitGesture.END - ExitGesture.START)
        canvas.save()
        canvas.scale(view.width / 480f, view.height / 640f)
        canvas.drawColor(0x9906080e.toInt())
        canvas.translate(0f, ExitGesture.Y)
        ink.style = Paint.Style.FILL
        ink.color = 0xd61c1c20.toInt()
        canvas.drawRoundRect(44f, -50f, 436f, 50f, 50f, 50f, ink)
        ink.style = Paint.Style.STROKE
        ink.strokeWidth = 1.6f
        ink.color = 0x60ffffff
        canvas.drawRoundRect(44f, -50f, 436f, 50f, 50f, 50f, ink)
        ink.style = Paint.Style.FILL
        ink.textSize = 30f
        ink.color = Color.WHITE
        ink.alpha = (245 * (1f - progress * 3f)).coerceAtLeast(0f).toInt()
        canvas.drawText("slide to unlock", 279f, 10f, ink)
        ink.color = 0xfffff1ce.toInt()
        canvas.drawCircle(cx, 0f, 41f, ink)
        canvas.translate(cx, 0f)
        ink.style = Paint.Style.STROKE
        ink.strokeWidth = 6f
        ink.color = 0xff242227.toInt()
        canvas.drawPath(arrow, ink)
        canvas.restore()
    }
}
