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
    private val good = Verdict(true, true, true, true)
    private var review: (Int) -> Verdict = { good }
    private val calls = mutableListOf<String>()
    private val prompts = mutableListOf<String>()
    private var timeout = ""
    private var badPlan: String? = null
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
        badPlan?.toByteArray() ?: answer("Maple ${actions[n]} a tiny golden star beneath a curling fern.", "0.000041").toByteArray()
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

    @Test fun onePagePerRequestUsesPreviousImageAndFirstReviewAnchorAndRestoresPagesOffline() {
        val book = open()
        review = { n ->
            assertEquals(n, book.count)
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
        for (stop in listOf("drawing", "screening")) {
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

    @Test fun persistentInferenceRowsCaptureEveryPaidCallAndReferenceRatherThanCopyImages() {
        val book = open()
        repeat(6) { book.next() }
        val rows = open().inferences()
        assertEquals(17, rows.size)
        val records = rows.map { it.toByteArray().json() }
        assertEquals(calls, records.map { it["stage"].asString })
        for ((i, record) in records.withIndex()) {
            assertEquals("complete", record["outcome"].asString)
            assertTrue(record["latencyUs"].asLong >= 0)
            assertTrue(record["startedAtEpochMs"].asLong > 0)
            assertFalse(rows[i].contains("fake"))
            assertFalse(rows[i].contains("base64,"))
            assertFalse(rows[i].contains("Authorization"))
        }
        val plan = records[2]
        assertEquals(2, plan["page"].asInt)
        assertEquals(VISION_MODEL, plan["model"].asString)
        assertTrue(plan["prompt"].asJsonArray.first().asJsonObject["content"].asString.contains("8 to 14"))
        assertEquals(SEED, plan["prompt"].asJsonArray.last().asJsonObject["content"].asString)
        assertEquals("Maple carries a tiny golden star beneath a curling fern.", plan["result"].asString)
        assertEquals(41, plan["accountedMicrosUsd"].asInt)
        val draw = records[3]
        assertEquals(prompts[1], draw["prompt"].asString)
        assertEquals("0-page", draw["reference"].asString)
        assertEquals(8000, draw["quoteMicrosUsd"].asInt)
        assertEquals("0.008", draw["priceUsd"].asString)
        val image = draw["result"].asJsonObject
        assertEquals("1-raw", image["image"].asString)
        assertEquals(images[1].size, image["bytes"].asInt)
        assertArrayEquals(java.security.MessageDigest.getInstance("SHA-256").digest(images[1]),
            Base64.getDecoder().decode(image["sha256Base64"].asString))
        val check = records[4]
        val parts = check["prompt"].asJsonArray.single().asJsonObject["content"].asJsonArray
        assertEquals(listOf("0-page","1-page"), parts.filter { it.isJsonObject }.map { it.asJsonObject["image"].asString })
        assertEquals(good.encode(), check["result"].asString)
        assertEquals("0.00008105".toBigDecimal(), check["priceUsd"].asBigDecimal)
        assertEquals(82, check["accountedMicrosUsd"].asInt)
    }

    @Test fun rejectedReplyKeepsVisibleTextAndExactReportedCostAcrossLocalRecovery() {
        open().next()
        badPlan = answer("Unexpected caption.", "0.0000351")
        fails { open().next() }
        val rejected = open().inferences().last()
        val record = rejected.toByteArray().json()
        assertEquals("failed-caption", record["outcome"].asString)
        assertEquals("stop", record["finishReason"].asString)
        assertEquals("Unexpected caption.", record["result"].asString)
        assertEquals("0.0000351".toBigDecimal(), record["priceUsd"].asBigDecimal)
        assertEquals(1500, record["reservedMicrosUsd"].asInt)
        assertFalse(record.has("accountedMicrosUsd"))
        open().next()
        assertEquals(rejected, open().inferences()[2])
        assertEquals(5, open().inferences().size)
    }

    @Test fun transportFailureRecordsUnknownPriceAndNeverLogsExceptionText() {
        timeout = "draw"
        fails { open().next() }
        val entry = open().inferences().single()
        assertFalse(entry.contains("response lost"))
        val row = entry.toByteArray().json()
        assertTrue(row["priceUsd"].isJsonNull && row["result"].isJsonNull)
        assertTrue(row["latencyUs"].asLong >= 0)
        assertEquals("failed-transport", row["outcome"].asString)
        assertEquals(8000, row["reservedMicrosUsd"].asInt)
        fails { open().next() }
        assertEquals(listOf(entry), open().inferences())
    }

    @Test fun echoOfKeyOrUnexpectedFieldsDoesNotLeakIntoDiagnostics() {
        open().next()
        badPlan = answer("repeated fake credential", "0.00003").dropLast(1) +
            ""","hidden":"private-data"}"""
        fails { open().next() }
        val entry = open().inferences().last()
        assertFalse(entry.contains("fake") || entry.contains("private-data"))
        assertEquals("[redacted]", entry.toByteArray().json()["result"].asString)
    }

    @Test fun crashDuringCallLeavesStartedRecordAndBlocksRepurchase() {
        class ProcessDeath : Error()
        val book = open()
        review = {
            val started = open().inferences().last().toByteArray().json()
            assertEquals("started", started["outcome"].asString)
            assertTrue(started["priceUsd"].isJsonNull && started["latencyUs"].isJsonNull)
            throw ProcessDeath()
        }
        assertThrows(ProcessDeath::class.java) { book.next() }
        val reopened = open()
        assertEquals("started", reopened.inferences().last().toByteArray().json()["outcome"].asString)
        fails { reopened.next() }
        assertEquals(listOf("draw", "inspect"), calls)
    }

    @Test fun corruptDiagnosticDoesNotHideOtherRowsOrChangeBilling() {
        open().next()
        val status = open().status()
        val last = open().inferences().last()
        File(temp.root, "maple-star-v1/0-inference-draw.json").writeText("malformed")
        assertEquals("unreadable", open().inferences().first().toByteArray().json()["outcome"].asString)
        assertEquals(last, open().inferences().last())
        assertEquals(status, open().status())
    }
}
