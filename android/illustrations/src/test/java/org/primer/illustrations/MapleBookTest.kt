package org.primer.illustrations

import com.google.gson.JsonPrimitive
import java.io.File
import java.util.Base64
import java.util.zip.ZipFile
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class MapleBookTest {
    @get:Rule val temp = TemporaryFolder()
    private val images by lazy {
        val pack = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer").map(::File).first { it.isFile }
        ZipFile(pack).use { zip ->
            List(PAGE_LIMIT) { n ->
                zip.getInputStream(zip.getEntry("pages/page-00${n + 1}.jpg")).use { it.readBytes() }
            }
        }
    }
    private fun data(n: Int) = "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(images[n])
    private val actions = listOf("discovers", "carries", "finds", "offers", "lifts", "hugs")
    private val good = Verdict(true, true, true, true, Box(100,100,800,900),
        listOf(Hotspot("Star", Box(300,300,400,400))))
    private var review: (Int) -> Verdict = { good }
    private val calls = mutableListOf<String>()
    private val prompts = mutableListOf<String>()
    private var timeout = ""
    private var drawCost = "0.008"

    private fun paid(stage: String, key: String?) {
        assertEquals("fake", key)
        calls.add(stage)
        if (timeout == stage) error("response lost")
    }

    private fun answer(content: String, cost: String) =
        """{"model":"$VISION_MODEL","provider":"DeepInfra","choices":[{"finish_reason":"stop","message":{"content":${JsonPrimitive(content)}}}],"usage":{"cost":$cost}}"""

    private val writer = NextScene { path, bytes, key ->
        assertEquals("/chat/completions", path)
        paid("plan", key)
        val n = calls.count { it == "plan" }
        val history = requireNotNull(bytes).json()["messages"].asJsonArray.last().asJsonObject["content"].asString
        assertEquals(minOf(n, 3), history.lines().size)
        if (n == 1) assertEquals(SEED, history)
        answer("Maple ${actions[n]} a tiny golden star beneath a curling fern.", "0.000041").toByteArray()
    }

    private val router = Router { path, bytes, key ->
        val id = "black-forest-labs/flux-3-image-klein"
        when (path) {
            "/images/models/$id/endpoints" -> """{"id":"$id","endpoints":[{"provider_tag":"black-forest-labs","pricing":[{"billable":"output_image","unit":"image","variant":"768","cost_usd":0.008}]}]}"""
            "/images" -> {
                paid("draw", key)
                val body = requireNotNull(bytes).json()
                val n = prompts.size
                prompts.add(body["prompt"].asString)
                if (n == 0) assertFalse(body.has("input_references"))
                else assertEquals(data(n - 1), body["input_references"].asJsonArray.single().asJsonObject["image_url"].asJsonObject["url"].asString)
                """{"data":[{"b64_json":"${data(n).substringAfter(',')}"}],"usage":{"cost":$drawCost}}"""
            }
            else -> throw AssertionError(path)
        }.toByteArray()
    }

    private val vision = Vision { path, bytes, key ->
        when (path) {
            "/models/$VISION_MODEL/endpoints" -> """{"data":{"id":"$VISION_MODEL","architecture":{"input_modalities":["image"]},"endpoints":[{"tag":"deepinfra/fp8","pricing":{"prompt":"0.000000098","completion":"0.000000294"}}]}}"""
            "/chat/completions" -> {
                paid("inspect", key)
                val n = calls.count { it == "inspect" } - 1
                val content = requireNotNull(bytes).json()["messages"].asJsonArray.single().asJsonObject["content"].asJsonArray
                val urls = content.mapNotNull { it.asJsonObject["image_url"]?.asJsonObject?.get("url")?.asString }
                assertEquals(if (n == 0) listOf(data(0)) else listOf(data(0), data(n)), urls)
                answer(review(n).encode(), "0.00008105")
            }
            else -> throw AssertionError(path)
        }.toByteArray()
    }

    private fun open(convert: (ByteArray) -> ByteArray = { it }) = MapleBook(temp.root, convert, vision, router, writer)
    private fun MapleBook.next(index: Int = count) = advance(index, { "fake" }, { true }, {})
    private fun fails(block: () -> Unit) = assertThrows(Exception::class.java) { block() }

    @Test fun onePagePerRequestUsesPreviousImageAndFirstReviewAnchorAndRestoresAllLabelsOffline() {
        val book = open()
        review = { n ->
            assertEquals(n, book.count)
            assertNull(book.label(n, 150f, 200f))
            assertEquals(n, open().count)
            if (n == 0) good.copy(consistent = false) else good
        }
        assertEquals(6, book.limit)
        repeat(book.limit) { n ->
            book.next()
            assertEquals(n + 1, book.count)
            assertArrayEquals(images[n], book.page(n))
            assertEquals("pages=${n+1}/6 pending=false spendMicros=${8082 + 8123 * n}", book.status())
            fails { book.next(n) }
        }
        assertEquals(maplePrompt(SEED), prompts.first())
        val second = "Maple carries a tiny golden star beneath a curling fern"
        assertTrue(prompts[1].endsWith(maplePrompt(second) + Refinement.BEAR.suffix))
        assertFalse(prompts[2].contains(Refinement.BEAR.suffix))
        val reopened = open { throw AssertionError("unexpected conversion") }
        assertEquals(book.status(), reopened.status())
        assertTrue(reopened.details().startsWith("1=$SEED "))
        repeat(6) { n ->
            reopened.page(n).fill(0)
            assertArrayEquals(images[n], reopened.page(n))
            assertEquals("Star", reopened.label(n, 150f, 200f))
            assertEquals("Bear", reopened.label(n, 80f, 100f))
            assertNull(reopened.label(n, 470f, 600f))
        }
        fails { reopened.next() }
        assertEquals(listOf("draw", "inspect") + List(5) { listOf("plan", "draw", "inspect") }.flatten(), calls)
    }

    @Test fun unsafePageIsWithheldAndNeverRegenerated() {
        review = { if (it == 0) good else good.copy(safe = false) }
        open().next()
        repeat(3) { fails { open().next() } }
        val book = open()
        assertEquals("pages=1/6 pending=false spendMicros=16205", book.status())
        assertArrayEquals(images[0], book.page(0))
        assertNull(book.label(1, 150f, 200f))
        fails { book.page(1) }
        assertEquals(listOf("draw", "inspect", "plan", "draw", "inspect"), calls)
    }

    @Test fun lostDrawCannotBeRepurchased() = lostResponse("draw", 16123)
    @Test fun lostReviewCannotBeRepurchased() = lostResponse("inspect", 17623)
    @Test fun lostPlanCannotBeRepurchased() {
        open().next()
        timeout = "plan"
        fails { open().next() }
        assertEquals("pages=1/6 pending=true spendMicros=9582",open().status())
        open().next()
        assertEquals("pages=2/6 pending=false spendMicros=17664",open().status())
        assertEquals(1,calls.count { it == "plan" })
        assertTrue(open().details().contains("lifting up a tiny golden star"))
    }

    private fun lostResponse(stage: String, total: Int) {
        open().next()
        timeout = stage
        fails { open().next() }
        assertEquals(stage, calls.last())
        val first = calls.toList()
        timeout = ""
        fails { open().next() }
        assertEquals(first, calls)
        assertEquals("pages=1/6 pending=true spendMicros=$total", open().status())
    }

    @Test fun losingReadinessBetweenStagesPreservesThePlanAndDrawing() {
        open().next()
        for (stop in listOf("drawing", "labeling")) {
            var ready = true
            fails { open().advance(1, { "fake" }, { ready }, { if (it == stop) ready = false }) }
            assertEquals(1, open().count)
            assertEquals(if (stop == "drawing") "plan" else "draw", calls.last())
        }
        open().next()
        assertEquals(2, open().count)
        assertEquals(listOf("draw", "inspect", "plan", "draw", "inspect"), calls)
    }

    @Test fun failedNormalizationCanResumeFromPaidRawBytes() {
        fails { open { error("decoder interrupted") }.next() }
        assertEquals("pages=0/6 pending=false spendMicros=8000", open().status())
        open().next()
        assertArrayEquals(images[0], open().page(0))
        assertEquals(listOf("draw", "inspect"), calls)
    }

    @Test fun staleAdvanceAndFailedReadinessCannotCharge() {
        val book = open()
        fails { book.next(1) }
        fails { book.advance(0, { "fake" }, { false }, {}) }
        assertTrue(calls.isEmpty())
        book.next()
        fails { book.next(0) }
        assertEquals(listOf("draw", "inspect"), calls)
    }

    @Test fun overQuoteBlocksAnotherOrder() {
        drawCost = "0.008001"
        repeat(2) { fails { open().next() } }
        assertEquals(listOf("draw"), calls)
        assertEquals("pages=0/6 pending=true spendMicros=8000", open().status())
    }

    @Test fun tamperedPageBlocksItselfAndFollowingPagesWithoutRepurchase() {
        val book = open()
        repeat(3) { book.next() }
        val before = calls.toList()
        File(temp.root, "maple-star-v1/1-page").writeBytes(images[0])
        val reopened = open()
        assertEquals(1, reopened.count)
        assertArrayEquals(images[0], reopened.page(0))
        fails { reopened.next() }
        assertEquals(before, calls)
    }
}
