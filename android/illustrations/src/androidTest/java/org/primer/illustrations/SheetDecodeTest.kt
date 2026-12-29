package org.primer.illustrations

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import java.io.ByteArrayOutputStream
import org.junit.Assert.*
import org.junit.Test

class SheetDecodeTest {
    @Test fun normalizedPagesFollowReadingOrderWithoutNeighboringColors() {
        for (layout in listOf(SheetLayout.DEFAULT, SheetLayout(3, 4), SheetLayout(4, 4))) {
            val sheet = Bitmap.createBitmap(1377, 1841, Bitmap.Config.ARGB_8888)
            val canvas = Canvas(sheet)
            val paint = Paint()
            val colors = List(layout.cells) { Color.rgb(16 * it, 128, 240 - it * 16) }
            for ((i, color) in colors.withIndex()) {
                val x = i % layout.columns
                val y = i / layout.columns
                paint.color = color
                canvas.drawRect((x * sheet.width / layout.columns).toFloat(), (y * sheet.height / layout.rows).toFloat(),
                    ((x + 1) * sheet.width / layout.columns).toFloat(), ((y + 1) * sheet.height / layout.rows).toFloat(), paint)
            }
            val bytes = ByteArrayOutputStream()
            assertTrue(sheet.compress(Bitmap.CompressFormat.PNG, 100, bytes))
            sheet.recycle()
            val pages = splitSheet(bytes.toByteArray(), layout)
            assertEquals(layout.cells, pages.size)
            for ((i, page) in pages.withIndex()) {
                validate(page)
                val bitmap = BitmapFactory.decodeByteArray(page, 0, page.size)
                assertEquals(480, bitmap.width)
                assertEquals(640, bitmap.height)
                assertEquals(Color.red(colors[i]).toDouble(), Color.red(bitmap.getPixel(240, 320)).toDouble(), 3.0)
                bitmap.recycle()
            }
        }
    }

    @Test fun malformedMediaFailsClosed() {
        assertThrows(Exception::class.java) { splitSheet(byteArrayOf(1, 2, 3), SheetLayout.DEFAULT) }
        assertThrows(IllegalArgumentException::class.java) { splitSheet(illustrate(0), SheetLayout.DEFAULT) }
    }
}
