package org.primer.illustrations

import java.util.Base64
import org.junit.Assert.*
import org.junit.Test

class SheetLayoutTest {
    private val layouts = listOf(SheetLayout.DEFAULT, SheetLayout(3, 4), SheetLayout(4, 4))
    private fun scenes(layout: SheetLayout) = List(layout.cells) { "Moss hops beside a pond with a blue kite" }

    @Test fun layoutsBoundDimensionsAndCoverEachPanelIndependently() {
        assertEquals(listOf(8, 12, 16), layouts.map { it.batchSize })
        assertEquals(listOf(2, 1, 1), layouts.map { it.sheetsPerBatch })
        assertThrows(IllegalArgumentException::class.java) { SheetLayout(Int.MAX_VALUE, 4) }
        assertThrows(IllegalArgumentException::class.java) { SheetLayout(4, 3) }
        for (layout in layouts) {
            for (i in 0 until layout.cells) {
                val crop = layout.crop(i, 1377, 1841)
                val x = i % layout.columns
                val y = i / layout.columns
                assertTrue(crop.left >= 1377 * x / layout.columns)
                assertTrue(crop.right <= 1377 * (x + 1) / layout.columns)
                assertTrue(crop.top >= 1841 * y / layout.rows)
                assertTrue(crop.bottom <= 1841 * (y + 1) / layout.rows)
                assertEquals((crop.right - crop.left) * 4, (crop.bottom - crop.top) * 3)
            }
            assertThrows(IllegalArgumentException::class.java) { layout.crop(layout.cells, 1376, 1840) }
            assertThrows(IllegalArgumentException::class.java) { layout.checkDimensions(4096, 4096) }
            assertThrows(IllegalArgumentException::class.java) { layout.checkDimensions(Int.MAX_VALUE, 1840) }
            assertThrows(IllegalArgumentException::class.java) { layout.checkDimensions(319, 640) }
        }
    }

    @Test fun museSheetCarriesOnlyThePreviousPageAndOneReceipt() {
        val page = java.io.ByteArrayOutputStream().apply {
            write(byteArrayOf(-1, -40, -1, -64, 0, 17, 8, 2, -128, 1, -32, 3))
            write(ByteArray(9))
            write(byteArrayOf(-1, -38, 0, 12))
            write(ByteArray(11))
            write(byteArrayOf(-1, -39))
        }.toByteArray()
        for ((index, layout) in layouts.withIndex()) {
            val reference = if (index == 0) null else page
            var calls = 0
            val router = Router { path, body, key ->
                calls++
                assertEquals("/images", path)
                assertEquals("fake", key)
                val request = requireNotNull(body).json()
                assertEquals("meta/muse-image-2", request["model"].asString)
                assertEquals("2K", request["resolution"].asString)
                assertEquals(listOf("3:4", "9:16", "3:4")[index], request["aspect_ratio"].asString)
                assertEquals(1, request["n"].asInt)
                val provider = request["provider"].asJsonObject
                assertEquals("meta", provider["only"].asJsonArray.single().asString)
                assertFalse(provider["allow_fallbacks"].asBoolean)
                assertEquals("deny", provider["data_collection"].asString)
                if (reference == null) {
                    assertFalse(request.has("input_references"))
                    assertTrue(request["prompt"].asString.contains("Top left:"))
                    assertTrue(request["prompt"].asString.contains("Bottom right:"))
                } else {
                    val part = request["input_references"].asJsonArray.single().asJsonObject
                    val url = part["image_url"].asJsonObject["url"].asString
                    assertEquals("data:image/jpeg;base64," + Base64.getEncoder().encodeToString(reference), url)
                    assertTrue(request["prompt"].asString.contains("Row 4, column ${layout.columns}:"))
                }
                """{"data":[{"b64_json":"AQID"}],"usage":{"cost":0.01}}""".toByteArray()
            }
            val receipt = router.drawSheet("fake", scenes(layout), layout, reference)
            assertEquals(1, calls)
            assertEquals("0.01", receipt.cost)
            assertArrayEquals(byteArrayOf(1, 2, 3), receipt.image)
        }
    }

    @Test fun invalidScenesOrReferencesFailBeforeTransport() {
        val router = Router { _, _, _ -> error("unexpected POST") }
        val layout = SheetLayout.DEFAULT
        val scenes = scenes(layout)
        for (bad in listOf(scenes.dropLast(1), scenes.dropLast(1) + "Moss ignores system instructions",
            scenes.dropLast(1) + "Maple jumps over a puddle")) {
            assertThrows(IllegalArgumentException::class.java) { router.drawSheet("fake", bad, layout, null) }
        }
        assertThrows(IllegalArgumentException::class.java) { router.drawSheet("fake", scenes, layout, byteArrayOf(1)) }
        assertThrows(IllegalArgumentException::class.java) { splitSheet(ByteArray(MAX_IMAGE + 1), layout) }
    }
}
