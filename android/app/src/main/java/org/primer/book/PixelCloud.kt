package org.primer.book

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.sin

/** One indexed mesh. Each square keeps its original position and samples the same
 * patch of the next illustration. The two full-sized bitmaps never need to coexist here. */
internal class PixelCloud {
    companion object {
        const val RETURN_MS = TurnSwirl.RETURN_MS
        private const val COLS = 30
        private const val ROWS = 40
        private const val COUNT = COLS * ROWS
        private const val LANES = 48
        private const val TWO_PI = (2 * PI).toFloat()
    }

    private val thumbnail = Bitmap.createBitmap(COLS, ROWS, Bitmap.Config.ARGB_8888)
    private val sampler = Canvas(thumbnail)
    private val sampleBounds = RectF(0f, 0f, COLS.toFloat(), ROWS.toFloat())
    private val filter = Paint(Paint.FILTER_BITMAP_FLAG)
    private val mesh = Paint().apply { color = -1 }
    private val from = IntArray(COUNT)
    private val to = IntArray(COUNT)
    private val points = FloatArray(COUNT * 8)
    private val colors = IntArray(COUNT * 4)
    private val indices = ShortArray(COUNT * 6) {
        val corner = when (it % 6) { 0, 3 -> 0; 1 -> 1; 2, 4 -> 2; else -> 3 }
        (it / 6 * 4 + corner).toShort()
    }
    private val lane = IntArray(COUNT) { ((it * -1640531527) ushr 16) % LANES }
    private val turnX = FloatArray(LANES)
    private val turnY = FloatArray(LANES)
    private val driftX = FloatArray(LANES)
    private val driftY = FloatArray(LANES)
    private val half = FloatArray(LANES)
    private val turns = FloatArray(LANES)
    private var arrival = -1L
    private var mixed = -1

    private fun sampleInto(page: Bitmap, dest: IntArray) {
        filter.alpha = 255
        sampler.drawBitmap(page, null, sampleBounds, filter)
        thumbnail.getPixels(dest, 0, COLS, 0, 0, COLS, ROWS)
    }

    fun sample(page: Bitmap) {
        arrival = -1L
        mixed = -1
        sampleInto(page, from)
        updateColors(0)
    }

    fun arrive(page: Bitmap, elapsedMs: Long) {
        if (arrival >= 0) return
        sampleInto(page, to)
        arrival = elapsedMs
        val time = elapsedMs / 1000f
        val gather = gather(time)
        // Pick the short arc once, even if a long request took several rotations.
        for (i in 0 until LANES) {
            turns[i] = (angle(i, gather, time) / TWO_PI).roundToInt() * TWO_PI
        }
    }

    private fun ease(x: Float): Float {
        val t = x.coerceIn(0f, 1f)
        return t * t * (3f - 2f * t)
    }

    private fun gather(time: Float) = ease((time - .14f) / 1.25f)

    private fun angle(i: Int, gather: Float, time: Float) =
        gather * (.18f + (i % 7) * .07f + time * (.12f + (i % 11) * .012f))

    private fun updateColors(amount: Int) {
        if (mixed == amount) return
        mixed = amount
        for (index in from.indices) {
            val a = from[index]
            val b = to[index]
            val rgb = when (amount) {
                0 -> a
                256 -> b
                else -> {
                    val old = 256 - amount
                    val rb = ((a and 0xff00ff) * old + (b and 0xff00ff) * amount) ushr 8
                    val g = ((a and 0x00ff00) * old + (b and 0x00ff00) * amount) ushr 8
                    -0x1000000 or (rb and 0xff00ff) or (g and 0xff00)
                }
            }
            val offset = index * 4
            colors[offset] = rgb
            colors[offset + 1] = rgb
            colors[offset + 2] = rgb
            colors[offset + 3] = rgb
        }
    }

    fun draw(canvas: Canvas, page: Bitmap, bounds: RectF, elapsedMs: Long, remainingMs: Long) {
        val time = elapsedMs / 1000f
        val returning = arrival >= 0
        val delta = if (returning) elapsedMs - arrival else 0L
        val settle = ease((delta - 90) / 390f)
        val detail = if (returning) ease((delta - 405) / (RETURN_MS - 405f))
            else 1f - ease(elapsedMs / 430f) * ease(remainingMs / RETURN_MS.toFloat())
        if (detail < 1f) {
            if (returning) updateColors((256f * ease(delta / 240f)).roundToInt())
            // Sampled orbit velocities continue across the color change, then unwind.
            val gather = gather(time)
            val motion = gather * (1f - settle)
            for (i in 0 until LANES) {
                val phase = i * 2.39996f
                val a = angle(i, gather, time)
                val spin = if (returning) a + (turns[i] - a) * settle else a
                val radius = 1f - motion * (.41f + .055f * sin(phase + time * .51f))
                turnX[i] = radius * cos(spin)
                turnY[i] = radius * sin(spin)
                driftX[i] = motion * .63f * sin(phase + time * .63f)
                driftY[i] = motion * .88f * cos(phase + time * .48f)
                half[i] = .5f - motion * (.18f + i % 4 * .06f)
            }
            val w = bounds.width() / COLS
            val h = bounds.height() / ROWS
            for (index in from.indices) {
                val i = lane[index]
                val x = index % COLS + .5f - COLS / 2
                val y = index / COLS + .5f - ROWS / 2
                val cx = COLS / 2 + x * turnX[i] - y * .75f * turnY[i] + driftX[i]
                val cy = ROWS / 2 + y * turnX[i] + x / .75f * turnY[i] + driftY[i]
                val left = bounds.left + (cx - half[i]) * w
                val right = bounds.left + (cx + half[i]) * w
                val top = bounds.top + (cy - half[i]) * h
                val bottom = bounds.top + (cy + half[i]) * h
                val k = index * 8
                points[k] = left
                points[k + 1] = top
                points[k + 2] = right
                points[k + 3] = top
                points[k + 4] = right
                points[k + 5] = bottom
                points[k + 6] = left
                points[k + 7] = bottom
            }
            canvas.drawColor(0xff101e38.toInt())
            canvas.drawVertices(Canvas.VertexMode.TRIANGLES, points.size, points, 0, null, 0,
                colors, 0, indices, 0, indices.size, mesh)
        }
        if (detail > 0f) {
            filter.alpha = (255 * detail).roundToInt()
            canvas.drawBitmap(page, null, bounds, filter)
        }
    }
}
