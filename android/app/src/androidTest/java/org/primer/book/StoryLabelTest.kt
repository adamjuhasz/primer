package org.primer.book

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Exercise the packaged variation tables through Android's own text renderer. */
class StoryLabelTest {
    private val resources = InstrumentationRegistry.getInstrumentation().targetContext.resources

    private fun render(label: StoryLabel): IntArray {
        val bitmap = Bitmap.createBitmap(320, 80, Bitmap.Config.ARGB_8888)
        return try {
            label.draw(Canvas(bitmap), 160f, 40f)
            IntArray(320 * 80).also { bitmap.getPixels(it, 0, 320, 0, 0, 320, 80) }
        } finally {
            bitmap.recycle()
        }
    }

    @Test fun variableWeightAndItalicCanBeChangedAndReset() {
        val label = StoryLabel(resources, "slide to unlock", 30f, 248f, Color.WHITE)
        val original = render(label)
        for (italic in listOf(false, true)) {
            var ink = 0
            for (weight in listOf(300f, 400f, 525.5f, 700f)) {
                label.setStyle(weight, italic)
                val pixels = render(label)
                val total = pixels.sumOf { Color.alpha(it) }
                assertTrue("weight=$weight italic=$italic ink=$total previous=$ink", total > ink)
                ink = total
                assertTrue(pixels.indices.all { it % 320 in 35..284 || pixels[it] == 0 })
                if (weight == 400f) assertEquals(!italic, pixels.contentEquals(original))
            }
            val bold = render(label)
            label.setStyle(900f, italic)
            assertTrue(bold.contentEquals(render(label)))
        }
        label.setStyle()
        assertTrue(original.contentEquals(render(label)))
    }

    @Test fun underlineClearsDescendersAndStaysInsideFittedInkWidth() {
        val label = StoryLabel(resources, "A sleepy dragon", 46f, 180f, Color.WHITE)
        label.setStyle(625f, italic = true)
        val plain = render(label)
        label.setStyle(625f, italic = true, underline = true)
        val pixels = render(label)
        assertFalse(plain.contentEquals(pixels))
        val rows = (0..79).map { y -> (0..319).count { x -> Color.alpha(pixels[y * 320 + x]) > 0 } }
        val last = rows.indexOfLast { it > 0 }
        assertTrue(last in 1..78)
        assertTrue(rows.max() in 170..182)
        val gap = (last downTo 0).first { rows[it] == 0 }
        assertTrue(rows.take(gap).any { it > 0 })
        assertTrue(rows.drop(gap + 1).max() >= 170)
        label.setStyle(625f, italic = true)
        assertTrue(plain.contentEquals(render(label)))
    }
}
