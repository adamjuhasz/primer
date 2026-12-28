package org.primer.book

import android.content.res.Resources
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect

/** Fixed text in the book's 480 × 640 space. Only a face change needs new ink bounds. */
internal class StoryLabel(
    resources: Resources,
    private val text: String,
    private val size: Float,
    private val maxWidth: Float,
    color: Int,
    weight: Float = 400f,
    italic: Boolean = false,
    underline: Boolean = false
) {
    private val base = resources.getFont(R.font.primer_story)
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG).apply {
        typeface = base
        strokeCap = Paint.Cap.ROUND
        this.color = color
    }
    private val ink = Rect()
    private var currentWeight = Float.NaN
    private var currentItalic = false
    private var underlined = false
    private var centerX = 0f
    private var centerY = 0f
    private var lineY = 0f
    private var lineHalfWidth = 0f

    init {
        setStyle(weight, italic, underline)
    }

    fun setStyle(weight: Float = 400f, italic: Boolean = false, underline: Boolean = false) {
        val w = if (weight.isNaN()) 400f else weight.coerceIn(300f, 700f)
        if (currentWeight != w || currentItalic != italic) {
            // Start from the resource each time so variations never accumulate.
            paint.typeface = base
            if (w == 400f && !italic) {
                paint.setFontVariationSettings(null)
            } else {
                paint.setFontVariationSettings("'wght' $w, 'ital' ${if (italic) 1 else 0}")
            }
            currentWeight = w
            currentItalic = italic
            paint.textSize = size
            paint.getTextBounds(text, 0, text.length, ink)
            if (ink.width() > maxWidth) {
                paint.textSize = size * (maxWidth - 1f) / ink.width()
                paint.getTextBounds(text, 0, text.length, ink)
            }
            centerX = ink.exactCenterX()
        } else if (underlined == underline) return

        underlined = underline
        centerY = ink.exactCenterY()
        if (underlined && !ink.isEmpty) {
            // Keep the rounded caps within the ink width and clear even the lowest descender.
            val thickness = maxOf(1f, paint.underlineThickness, paint.textSize * 0.06f)
                .coerceAtMost(ink.width().toFloat())
            paint.strokeWidth = thickness
            val gap = maxOf(1f, paint.textSize * 0.055f)
            lineY = maxOf(paint.underlinePosition, ink.bottom + gap + thickness / 2f)
            lineHalfWidth = (ink.width() - thickness) / 2f
            centerY = (ink.top + lineY + thickness / 2f) / 2f
        }
    }

    fun draw(canvas: Canvas, x: Float, y: Float, alpha: Int = 255) {
        paint.alpha = alpha
        val baseline = y - centerY
        canvas.drawText(text, x - centerX, baseline, paint)
        if (underlined && !ink.isEmpty) {
            val line = baseline + lineY
            canvas.drawLine(x - lineHalfWidth, line, x + lineHalfWidth, line, paint)
        }
    }
}
