package org.primer.book

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader

/** The two curved leaves in the final 480x640 boot frame expand into the real page. */
internal class BookOpening(private val cover: Bitmap) {
    private val paper = Path()
    private val spread = RectF()
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val crease = Paint().apply {
        shader = LinearGradient(180f, 0f, 300f, 0f,
            intArrayOf(0x00000000, 0x24000000, 0x72000000, 0x44fff7df, 0x00fff7df),
            floatArrayOf(0f, .44f, .5f, .54f, 1f), Shader.TileMode.CLAMP)
    }
    private var start = -1L

    /** A null page draws only the cover. No polling while storage or policy is pending. */
    fun draw(canvas: Canvas, page: Bitmap?, time: Long): Boolean {
        if (page != null && start < 0L) start = time
        if (start >= 0L && time - start >= 420L) return false
        spread.set(0f, 0f, 480f, 640f)
        canvas.drawBitmap(cover, null, spread, paint)
        if (page == null || time <= start) return true

        val t = (time - start) / 420f
        val progress = t * t * (3f - 2f * t)
        val rest = 1f - progress
        // Anchor the spine at the illustration's gutter. Flatten the curl as the
        // edges reach the screen, keeping the illustration's aspect ratio intact.
        val top = 315f * rest
        val bottom = 640f - 268f * rest
        val width = 240f - 130f * rest
        val lower = width - 17f * rest
        paper.rewind()
        paper.moveTo(240f, top + 35f * rest)
        paper.cubicTo(240f - width * .25f, top - rest, 240f - width * .8f,
            top - 9f * rest, 240f - width, top)
        paper.lineTo(240f - lower, bottom)
        paper.quadTo(240f - lower * .5f, bottom - 10f * rest, 240f, bottom + 18f * rest)
        paper.quadTo(240f + lower * .5f, bottom - 10f * rest, 240f + lower, bottom)
        paper.lineTo(240f + width, top)
        paper.cubicTo(240f + width * .8f, top - 9f * rest, 240f + width * .25f,
            top - rest, 240f, top + 35f * rest)
        paper.close()

        val center = 320f + 30f * rest
        val halfHeight = width * (640f / 480f)
        spread.set(240f - width, center - halfHeight, 240f + width, center + halfHeight)
        canvas.save()
        canvas.clipPath(paper)
        canvas.drawColor(Color.rgb(255, 238, 191))
        paint.alpha = (255f * (t * 4f).coerceAtMost(1f)).toInt()
        canvas.drawBitmap(page, null, spread, paint)
        paint.alpha = 255
        crease.alpha = (rest * 255f).toInt()
        canvas.drawRect(spread, crease)
        canvas.restore()
        return true
    }
}
