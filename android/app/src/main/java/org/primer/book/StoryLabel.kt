package org.primer.book

import android.content.res.Resources
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect

/** Fixed text in the book's 480 × 640 space. Measure the ink once, including side bearings. */
internal class StoryLabel(
    resources: Resources,
    private val text: String,
    size: Float,
    maxWidth: Float,
    color: Int
) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG).apply {
        typeface = resources.getFont(R.font.primer_story)
        textSize = size
        this.color = color
    }
    private val centerX: Float
    private val centerY: Float

    init {
        val ink = Rect()
        paint.getTextBounds(text, 0, text.length, ink)
        if (ink.width() > maxWidth) {
            paint.textSize = size * (maxWidth - 1f) / ink.width()
            paint.getTextBounds(text, 0, text.length, ink)
        }
        centerX = ink.exactCenterX()
        centerY = ink.exactCenterY()
    }

    fun draw(canvas: Canvas, x: Float, y: Float, alpha: Int = 255) {
        paint.alpha = alpha
        canvas.drawText(text, x - centerX, y - centerY, paint)
    }
}
