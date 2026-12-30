package org.primer.book

import android.content.res.Resources
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Shader

/** One full-screen button. PageView owns the click, accessibility node and exit gesture. */
internal class KeepGoingView(resources: Resources) {
    companion object {
        const val LABEL = "Keep going"
        const val ROLE = "android.widget.Button"
        private const val INK = 0xff132540.toInt()
        private const val PAPER = 0xffffefc9.toInt()
        private const val GOLD = 0xffffc743.toInt()
        private const val FOX = 0xffff641d.toInt()
    }

    private val title = StoryLabel(resources, LABEL, 69f, 391f, INK, weight = 595f)
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val sky = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        shader = LinearGradient(0f, 12f, 0f, 365f, 0xff203757.toInt(), 0xff347b80.toInt(), Shader.TileMode.CLAMP)
    }
    private val arrow = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = 0xffac381a.toInt()
        style = Paint.Style.STROKE
        strokeWidth = 16f
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    private val tip = Path().apply {
        moveTo(12f, 506f)
        lineTo(44f, 535f)
        lineTo(12f, 564f)
    }
    private val star = Path().apply {
        moveTo(0f, -29f)
        quadTo(4f, -7f, 24f, 0f)
        quadTo(4f, 7f, 0f, 29f)
        quadTo(-4f, 7f, -24f, 0f)
        quadTo(-4f, -7f, 0f, -29f)
    }
    // Draw one side, then reflect about the spine. The cheeks and ears sit
    // behind the page edges and the paws come over the top.
    private val ear = Path().apply {
        moveTo(20f, 203f)
        quadTo(67f, 124f, 136f, 97f)
        quadTo(148f, 92f, 152f, 106f)
        quadTo(180f, 198f, 140f, 261f)
        close()
    }
    private val innerEar = Path().apply {
        moveTo(67f, 183f)
        quadTo(93f, 146f, 133f, 126f)
        quadTo(145f, 166f, 130f, 214f)
        close()
    }
    private val cheek = Path().apply {
        moveTo(-2f, 304f)
        cubicTo(51f, 243f, 131f, 262f, 164f, 226f)
        quadTo(163f, 249f, 148f, 260f)
        quadTo(163f, 259f, 174f, 249f)
        quadTo(167f, 326f, 83f, 355f)
        lineTo(-2f, 393f)
        close()
    }
    private val nose = Path().apply {
        moveTo(-17f, 299f)
        cubicTo(-23f, 285f, 23f, 285f, 17f, 299f)
        quadTo(0f, 326f, -17f, 299f)
    }
    private val smile = Path().apply {
        moveTo(-24f, 317f)
        quadTo(-13f, 330f, 0f, 311f)
        quadTo(13f, 330f, 24f, 317f)
    }
    private val book = Path().apply {
        moveTo(-228f, 344f)
        cubicTo(-157f, 314f, -66f, 321f, 0f, 372f)
        cubicTo(66f, 321f, 157f, 314f, 228f, 344f)
        lineTo(228f, 565f)
        quadTo(228f, 612f, 181f, 612f)
        lineTo(-181f, 612f)
        quadTo(-228f, 612f, -228f, 565f)
        close()
    }

    private fun star(canvas: Canvas, x: Float, y: Float, size: Float) {
        canvas.save()
        canvas.translate(x, y)
        canvas.scale(size, size)
        canvas.drawPath(star, paint)
        canvas.restore()
    }

    /** Draw in unscaled view coordinates, before the launcher slider. */
    fun draw(canvas: Canvas, width: Int, height: Int, pressed: Boolean = false) {
        canvas.drawColor(INK)
        val scale = minOf(width / 480f, height / 640f)
        canvas.save()
        canvas.translate(width / 2f, (height - 640f * scale) / 2f)
        canvas.scale(scale, scale)
        // Depress the whole surface on contact, leaving the bottom edge fixed.
        paint.color = 0xffc77e39.toInt()
        canvas.drawRoundRect(-228f, 360f, 228f, 626f, 47f, 47f, paint)
        if (pressed) canvas.translate(0f, 10f)
        canvas.drawRoundRect(-228f, 12f, 228f, 450f, 47f, 47f, sky)
        paint.color = GOLD
        star(canvas, 0f, 90f, 1f)
        star(canvas, -81f, 60f, .32f)
        star(canvas, 194f, 182f, .36f)
        star(canvas, -193f, 204f, .5f)
        paint.color = PAPER
        canvas.drawCircle(80f, 68f, 4f, paint)
        canvas.drawCircle(-186f, 115f, 3f, paint)
        canvas.drawCircle(174f, 89f, 3f, paint)
        paint.color = FOX
        canvas.drawOval(-151f, 155f, 151f, 369f, paint)
        repeat(2) {
            paint.color = FOX
            canvas.drawPath(ear, paint)
            paint.color = 0xff9d3021.toInt()
            canvas.drawPath(innerEar, paint)
            paint.color = PAPER
            canvas.drawPath(cheek, paint)
            paint.color = INK
            canvas.drawCircle(65f, 244f, 14f, paint)
            paint.color = PAPER
            canvas.drawCircle(61f, 239f, 4f, paint)
            paint.color = 0xffffb27c.toInt()
            canvas.drawOval(83f, 273f, 119f, 290f, paint)
            canvas.scale(-1f, 1f)
        }
        paint.color = INK
        canvas.drawPath(nose, paint)
        paint.style = Paint.Style.STROKE
        paint.strokeWidth = 5f
        paint.strokeCap = Paint.Cap.ROUND
        canvas.drawPath(smile, paint)
        paint.style = Paint.Style.FILL
        canvas.translate(0f, -10f)
        paint.color = GOLD
        canvas.drawPath(book, paint)
        canvas.translate(0f, 10f)
        paint.color = PAPER
        canvas.drawPath(book, paint)
        repeat(2) {
            paint.color = 0xffedc18c.toInt()
            canvas.drawOval(104f, 319f, 168f, 361f, paint)
            paint.color = FOX
            canvas.drawOval(104f, 306f, 168f, 355f, paint)
            paint.color = 0xffcf3c18.toInt()
            paint.strokeWidth = 4f
            canvas.drawLine(126f, 341f, 126f, 353f, paint)
            canvas.drawLine(146f, 341f, 146f, 353f, paint)
            canvas.scale(-1f, 1f)
        }
        title.draw(canvas, 0f, 439f)
        canvas.drawLine(-44f, 535f, 39f, 535f, arrow)
        canvas.drawPath(tip, arrow)
        canvas.restore()
    }
}
