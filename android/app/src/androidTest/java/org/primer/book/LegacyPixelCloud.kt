package org.primer.book

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.sin

/** One square per sampled patch. Work at half resolution and upload one bitmap per frame. */
internal class LegacyPixelCloud {
    private companion object {
        const val WIDTH = 240
        const val HEIGHT = 320
        const val TILE = 8
        const val COLS = WIDTH / TILE
        const val ROWS = HEIGHT / TILE
        const val LANES = 48
    }

    private val thumbnail = Bitmap.createBitmap(COLS, ROWS, Bitmap.Config.ARGB_8888)
    private val sampleCanvas = Canvas(thumbnail)
    private val sampleBounds = RectF(0f, 0f, COLS.toFloat(), ROWS.toFloat())
    private val filter = Paint(Paint.FILTER_BITMAP_FLAG)
    private val colors = IntArray(COLS * ROWS)
    private val pixels = IntArray(WIDTH * HEIGHT)
    private val buffer = Bitmap.createBitmap(WIDTH, HEIGHT, Bitmap.Config.ARGB_8888)
    private val brush = Paint().apply { isFilterBitmap = false }
    private val lane = IntArray(colors.size) { ((it * -1640531527) ushr 16) % LANES }
    private val turnX = FloatArray(LANES)
    private val turnY = FloatArray(LANES)
    private val driftX = FloatArray(LANES)
    private val driftY = FloatArray(LANES)

    fun sample(page: Bitmap) {
        sampleCanvas.drawBitmap(page, null, sampleBounds, filter)
        thumbnail.getPixels(colors, 0, COLS, 0, 0, COLS, ROWS)
    }

    private fun ease(x: Float): Float {
        val t = x.coerceIn(0f, 1f)
        return t * t * (3f - 2f * t)
    }

    fun draw(canvas: Canvas, page: Bitmap, bounds: RectF, elapsedMs: Long, remainingMs: Long) {
        val time = elapsedMs / 1000f
        val fade = ease(time / 0.46f) * ease(remainingMs / 850f)
        val gather = ease((time - 0.18f) / 1.9f)
        if (fade < 1f) canvas.drawBitmap(page, null, bounds, filter)
        // Nearby flecks follow different orbits. Share transforms across scattered
        // patches so only a few trigonometric calculations are needed per lane.
        for (i in 0 until LANES) {
            val phase = i * 2.39996f
            val angle = gather * (0.18f + (i % 7) * 0.07f + time * (0.12f + (i % 11) * 0.012f))
            val radius = 1f - gather * (0.41f + 0.055f * sin(phase + time * 0.51f))
            turnX[i] = radius * cos(angle)
            turnY[i] = radius * sin(angle)
            driftX[i] = gather * 10f * sin(phase + time * 0.63f)
            driftY[i] = gather * 14f * cos(phase + time * 0.48f)
        }
        pixels.fill(0xff101e38.toInt())
        for (index in colors.indices) {
            val i = lane[index]
            val x = (index % COLS) * TILE + TILE / 2 - WIDTH / 2
            val y = (index / COLS) * TILE + TILE / 2 - HEIGHT / 2
            val side = TILE - (gather * (3f + i % 4)).roundToInt()
            val left = (WIDTH / 2 + x * turnX[i] - y * 0.75f * turnY[i] + driftX[i] - side / 2f).roundToInt()
            val top = (HEIGHT / 2 + y * turnX[i] + x / 0.75f * turnY[i] + driftY[i] - side / 2f).roundToInt()
            if (left < 0 || top < 0 || left + side > WIDTH || top + side > HEIGHT) continue
            var offset = top * WIDTH + left
            repeat(side) {
                pixels.fill(colors[index], offset, offset + side)
                offset += WIDTH
            }
        }
        buffer.setPixels(pixels, 0, WIDTH, 0, 0, WIDTH, HEIGHT)
        brush.alpha = (255 * fade).roundToInt()
        canvas.drawBitmap(buffer, null, bounds, brush)
    }
}
