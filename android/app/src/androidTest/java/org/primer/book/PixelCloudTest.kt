package org.primer.book

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.RectF
import org.junit.After
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Fixed timestamps and a software canvas keep the effect independent of display refresh. */
class PixelCloudTest {
    private val cloud = PixelCloud()
    private val bounds = RectF(0f, 0f, 480f, 640f)
    private val frames = mutableListOf<Bitmap>()
    private val output = bitmap()
    private val canvas = Canvas(output)

    private fun bitmap() = Bitmap.createBitmap(480, 640, Bitmap.Config.ARGB_8888).also {
        frames.add(it)
    }

    @After fun recycle() {
        frames.forEach { it.recycle() }
    }

    private fun pattern() = bitmap().apply {
        val pixels = IntArray(width * height) { index ->
            val x = index % width
            val y = index / width
            Color.rgb(x % 256, y % 256, (x + y) % 256)
        }
        setPixels(pixels, 0, width, 0, 0, width, height)
    }

    private fun draw(page: Bitmap, elapsed: Long, remaining: Long = 0L): Bitmap {
        output.eraseColor(Color.TRANSPARENT)
        cloud.draw(canvas, page, bounds, elapsed, remaining)
        return output
    }

    @Test fun firstFrameAndSettledFramesPreserveEveryPixel() {
        val source = pattern()
        val target = bitmap().apply {
            val paint = android.graphics.Paint().apply { color = Color.YELLOW }
            eraseColor(Color.BLUE)
            Canvas(this).drawCircle(174f, 236f, 137f, paint)
        }
        cloud.sample(source)
        assertTrue(source.sameAs(draw(source, 0L, 2_000L)))
        assertFalse(source.sameAs(draw(source, 1_000L, 1_000L)))
        val arrival = 2_000L
        cloud.arrive(target, arrival)
        val end = arrival + PixelCloud.RETURN_MS
        assertTrue(target.sameAs(draw(target, end)))
        assertTrue(target.sameAs(draw(target, end + 16L)))
        assertTrue(target.sameAs(draw(target, end + 5_000L)))
    }

    @Test fun redAndBlueMixBeforeTheIncomingPageSettles() {
        val red = bitmap().apply { eraseColor(Color.RED) }
        val blue = bitmap().apply { eraseColor(Color.BLUE) }
        cloud.sample(red)
        val arrival = 2_000L
        draw(red, arrival)
        cloud.arrive(blue, arrival)
        val middle = draw(blue, arrival + 120L)
        val pixels = IntArray(middle.width * middle.height)
        middle.getPixels(pixels, 0, middle.width, 0, 0, middle.width, middle.height)
        assertTrue("Expected a visible blend of both pages", pixels.any {
            Color.alpha(it) > 0 && Color.red(it) in 80..175 &&
                Color.blue(it) in 80..175 && Color.green(it) < 32
        })
        assertTrue(blue.sameAs(draw(blue, arrival + PixelCloud.RETURN_MS)))
    }

    @Test fun cancellationReturnsToSourceAndResamplingClearsTheOldTransition() {
        val source = pattern()
        val other = bitmap().apply { eraseColor(Color.GREEN) }
        cloud.sample(source)
        val cancelled = 750L
        draw(source, cancelled, 1_250L)
        cloud.arrive(source, cancelled)
        assertTrue(source.sameAs(draw(source, cancelled + PixelCloud.RETURN_MS)))

        cloud.sample(source)
        draw(source, 1_000L, 1_000L)
        cloud.arrive(source, 1_000L)
        draw(source, 1_120L)
        cloud.sample(other)
        assertTrue(other.sameAs(draw(other, 0L, 2_000L)))
        assertFalse(other.sameAs(draw(other, 1_000L, 1_000L)))
        cloud.arrive(source, 2_000L)
        assertTrue(source.sameAs(draw(source, 2_000L + PixelCloud.RETURN_MS)))
    }
}
