package org.primer.illustrations

import java.io.File
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class IllustrationsTest {
    @get:Rule val dir = TemporaryFolder()
    private val book get() = Book(dir.root)
    private val image = byteArrayOf(1, 2, 3)
    private fun fails(block: () -> Unit) = assertThrows(Exception::class.java) { block() }

    @Test fun allSixReviewedPagesReadBackOfflineAfterReopen() {
        val calls = mutableListOf<String>()
        val router = Router { path, body, key ->
            assertEquals("", path)
            assertEquals("fake", key)
            val request = requireNotNull(body).decodeToString()
            assertTrue(request.contains(story[calls.size].prompt))
            assertTrue(request.contains(""""allow_fallbacks":false"""))
            assertTrue(request.contains(""""data_collection":"deny""""))
            calls.add(request)
            """{"data":[{"b64_json":"AQID"}],"usage":{"cost":0.04}}""".toByteArray()
        }
        for (i in story.indices) {
            book.generate(i, 40000) { prompt -> router.generate("fake", prompt) { it + i.toByte() } }
            assertFalse(book.ready())
            assertNull(book.read(i))
            book.approve(i, book.read(i, true)!!.id)
        }
        assertTrue(book.ready())
        story.indices.forEach { assertArrayEquals(image + it.toByte(), book.read(it)!!.data) }
        assertEquals(6, calls.size)
        assertTrue(book.entries().all { it.endsWith("40000 0.04") })
    }

    @Test fun snapshotRequiresCompleteValidApprovalsAndIgnoresDrafts() {
        for (i in story.indices) {
            book.stage(i, image + i.toByte())
            assertNull(snapshot(dir.root) {})
            book.approve(i, book.read(i, true)!!.id)
            book.stage(i, "unreviewed".toByteArray())
        }
        val first = requireNotNull(snapshot(dir.root) {})
        assertTrue(first.digest.matches(Regex("[a-f0-9]{64}")))
        story.indices.forEach { assertArrayEquals(image + it.toByte(), first.pages[it]) }
        assertEquals(first.digest, snapshot(dir.root) {}?.digest)
        book.approve(0, book.read(0, true)!!.id)
        assertNotEquals(first.digest, snapshot(dir.root) {}?.digest)
        assertNull(snapshot(dir.root) { error("media failed validation") })
        File(dir.root, "page-5").appendBytes(image)
        assertNull(snapshot(dir.root) {})
    }

    @Test fun modifiedDraftCannotReplaceApprovedPage() {
        book.stage(0, image)
        val id = book.read(0, true)!!.id
        book.approve(0, id)
        book.stage(0, image + 0)
        fails { book.approve(0, id) }
        book.reject(0)
        assertArrayEquals(image, book.read(0)!!.data)
        File(dir.root, "page-0").appendBytes(image)
        fails { book.read(0) }
    }

    @Test fun uncertainBillingSurvivesRestartAndBlocksDuplicates() {
        var calls = 0
        fails { book.generate(0, 40000) { calls++; error("timeout") } }
        assertTrue(book.pending())
        fails { book.generate(1, 40000) { calls++; Receipt(image, null) } }
        book.reconcile()
        book.generate(0, 40000) { calls++; Receipt(image, null) }
        fails { book.generate(0, 40000) { calls++; Receipt(image, null) } }
        fails { book.generate(1, 100001) { calls++; Receipt(image, null) } }
        assertEquals(2, calls)
    }

    @Test fun rejectMalformedMediaAndOversize() {
        fails { bounded(image.inputStream(), 2) }
        fails { book.stage(0, ByteArray(Book.MAX_PAGE + 1)) }
        for (response in listOf(
            """{"data":[{"url":"https://invalid.example","b64_json":"AQID"}]}""",
            """{"data":[{"b64_json":"AB=="}]}""",
            """{"data":[],"data":[{"b64_json":"AQID"}]}""",
            """{"data":[]}""", """{"error":{}}""", "broken"
        )) {
            val router = Router { _, _, _ -> response.toByteArray() }
            fails { router.generate("fake", story.first().prompt) { it } }
        }
    }

    @Test fun liveQuoteRejectsPricingChanges() {
        fun quote(price: String) = Router { path, body, key ->
            assertNull(body)
            assertNull(key)
            if (path == "/models") """{"data":[{"id":"recraft/recraft-v4"}]}""".toByteArray()
            else """{"id":"recraft/recraft-v4","endpoints":[{"provider_tag":"recraft","pricing":[{"billable":"output_image","unit":"image","cost_usd":$price}]}]}""".toByteArray()
        }.quote()
        assertEquals(40000, quote("0.04"))
        for (price in listOf("0.11", "-1", "null", "0.0", """0.02,"variant":"HD"""")) {
            fails { quote(price) }
        }
    }
}
