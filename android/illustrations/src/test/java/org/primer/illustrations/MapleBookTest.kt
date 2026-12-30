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
    @org.junit.Before fun legacy() = legacyOpening(temp.root)
    private val images by lazy {
        val pack = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer").map(::File).first { it.isFile }
        ZipFile(pack).use { zip ->
            List(6) { n ->
                zip.getInputStream(zip.getEntry("pages/page-00${n + 1}.jpg")).use { it.readBytes() }
            }
        }
    }
    private fun data(n: Int) = "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(images[n % images.size])
    private val actions = listOf("discovers", "carries", "finds", "offers", "lifts", "hugs", "tosses", "spins")
    private var onDraw: () -> Unit = {}
    private val calls = mutableListOf<String>()
    private val prompts = mutableListOf<String>()
    private val moss = "Moss paints stripes on a giant drum"
    private val pip = "Pip races a snail through the garden"
    private val seeds = mutableMapOf(0 to SEED)
    private var referenceSlot: Int? = null
    private var expectedHistory: List<String>? = null
    private var timeout = ""
    private var badPlan: String? = null
    private var retryAnswer: String? = null
    private var drawCost = "0.008"

    private fun paid(stage: String, key: String?) {
        assertEquals("fake", key)
        calls.add(stage)
        if (timeout == stage) error("response lost")
    }

    private fun answer(content: String, cost: String) =
        """{"model":"$WRITER_MODEL","provider":"DeepInfra","choices":[{"finish_reason":"stop","message":{"content":${JsonPrimitive(content)}}}],"usage":{"cost":$cost}}"""

    private val writer = NextScene { path, bytes, key ->
        assertEquals("/chat/completions", path)
        paid("plan", key)
        val n = calls.count { it == "plan" }
        val history = requireNotNull(bytes).json()["messages"].asJsonArray.last().asJsonObject["content"].asString
        val start = seeds.keys.last { it <= prompts.size }
        val pages = prompts.size - start
        if (pages == 0) {
            val scene = seeds.getValue(start)
            return@NextScene answer(oldOpening(scene).encode().decodeToString(), "0.000041").toByteArray()
        }
        if (expectedHistory == null) assertEquals(minOf(pages, 5), history.lines().size)
        else assertEquals(expectedHistory, history.lines())
        if (pages == 1) assertEquals(seeds.getValue(start), history)
        val hero = character(seeds.getValue(start))
        (if (retryAnswer != null && (n % 2 == 0 || badPlan == null)) retryAnswer else badPlan)?.toByteArray() ?: answer("$hero ${actions[n % actions.size]} a tiny golden star beneath a curling fern.", "0.000041").toByteArray()
    }

    private val router = Router { path, bytes, key ->
        assertEquals("/images",path)
        paid("draw", key)
        onDraw()
        val body = requireNotNull(bytes).json()
        val n = prompts.size
        prompts.add(body["prompt"].asString)
        if (n in seeds) {
            assertEquals(maplePrompt(seeds.getValue(n)), prompts.last())
            assertFalse(body.has("input_references"))
            assertFalse(body.toString().contains("data:image"))
            assertFalse(body.toString().contains("base64"))
        } else {
            val reference = body["input_references"].asJsonArray.single().asJsonObject
            assertEquals(data(referenceSlot ?: (n - 1)), reference["image_url"].asJsonObject["url"].asString)
        }
        """{"data":[{"b64_json":"${data(n).substringAfter(',')}"}],"usage":{"cost":$drawCost}}""".toByteArray()
    }

    private fun open(convert: (ByteArray) -> ByteArray = { it }) = MapleBook(temp.root, convert, router, writer)
    private fun MapleBook.next(index: Int = count) = advance(index, { "fake" }, { true }, {})
    private fun fails(block: () -> Unit) = assertThrows(Exception::class.java) { block() }

    @Test fun oldSingleImagePagesRequireAnExplicitTurn() {
        val book = open()
        book.next()
        book.next()
        assertTrue(book.isVisible(0))
        assertTrue(book.isSetEnd(0))
        assertTrue(book.isSetEnd(1))
        assertTrue(open().isSetEnd(1))
    }

    @Test fun tappingEarlierScenesBranchesWithoutReplacingCachedImagesOrReusingTheirFuture() {
        val book = open()
        repeat(5) { book.next() }
        val first = book.details().split(" | ").map { it.substringAfter('=') }
        referenceSlot = 1
        expectedHistory = first.take(2)
        book.advanceFrom(5, 1, { "fake" }, { true }, {})
        assertEquals(6, book.count)
        assertEquals(5, book.neighbor(1, true))
        assertEquals(1, book.neighbor(5, false))
        assertNull(book.neighbor(5, true))
        assertArrayEquals(images[2], book.page(2))
        assertArrayEquals(images[5], book.page(5))
        assertEquals(11, calls.size)

        val reopened = open()
        assertEquals(5, reopened.neighbor(1, true))
        assertEquals(1, reopened.neighbor(5, false))
        referenceSlot = null
        expectedHistory = first.take(2) + reopened.details().substringAfterLast('=')
        reopened.next()
        assertEquals(6, reopened.neighbor(5, true))
        referenceSlot = 0
        expectedHistory = listOf(SEED)
        reopened.advanceFrom(7, 0, { "fake" }, { true }, {})
        assertEquals(7, open().neighbor(0, true))
        assertEquals(15, calls.size)
        assertEquals(2, open().inferences(3).size)
    }

    @Test fun interruptedBranchCannotReuseAPaidPlanForAnotherParent() {
        val book = open()
        repeat(3) { book.next() }
        expectedHistory = listOf(SEED)
        referenceSlot = 0
        var ready = true
        fails { book.advanceFrom(3, 0, { "fake" }, { ready }) { if (it == "drawing") ready = false } }
        assertEquals(1, open().neighbor(0, true))
        val before = calls.toList()
        fails { open().next() }
        fails { open().advanceFrom(3, 3, { "fake" }, { true }, {}) }
        assertEquals(before, calls)
        open().advanceFrom(3, 0, { "fake" }, { true }, {})
        assertEquals(before + "draw", calls)
        assertEquals(3, open().neighbor(0, true))
        File(temp.root, "maple-star-v1/3-parent").writeText("1")
        fails { open().page(3) }
    }

    @Test fun keepsGoingBeyondSixAndOneHundredWithOnlyWriterAndImageCalls() {
        val book = open()
        repeat(102) { n ->
            book.next()
            assertEquals(n + 1, book.count)
            assertArrayEquals(images[n % images.size], book.page(n))
            assertEquals("pages=${n+1} pending=false spendMicros=${8000 + 8041 * n} unknownPrices=0", book.status())
            fails { book.next(n) }
        }
        assertEquals(maplePrompt(SEED), prompts.first())
        val reopened = open { throw AssertionError("unexpected conversion") }
        assertEquals(book.status(), reopened.status())
        assertEquals(20, reopened.inferences().size)
        assertEquals(1, reopened.inferences(1).size)
        assertEquals(2, reopened.inferences(101).size)
        assertArrayEquals(images.first(), reopened.page(0))
        assertArrayEquals(images.last(), reopened.page(101))
        assertEquals(listOf("draw") + List(101) { listOf("plan", "draw") }.flatten(), calls)
    }

    @Test fun afterRestartPageEightUsesOnlyScenesThreeThroughSevenInOrder() {
        val book = open()
        repeat(7) { book.next() }
        val expected = (3..7).map { page ->
            book.inferences(page).first().toByteArray().json()["result"].asString.removeSuffix(".")
        }
        val reopened = open()
        assertEquals(expected, reopened.details().split(" | ").map { it.substringAfter('=') })
        reopened.next()
        val plan = reopened.inferences(8).first().toByteArray().json()
        assertEquals(expected, plan["prompt"].asJsonArray.last().asJsonObject["content"].asString.lines())
    }

    @Test fun continuedGenerationBeyondFormerLimitsSurvivesRestartAndDoesNotOverflow() {
        drawCost = "3000.000001"
        open().next()
        open().next()
        val reopened = open()
        assertEquals("pages=2 pending=false spendMicros=6000000043 unknownPrices=0", reopened.status())
        assertArrayEquals(images[1], reopened.page(1))
        assertEquals(listOf("draw","plan","draw"), calls)
        assertEquals("3000.000001", reopened.inferences(1).single().toByteArray().json()["priceUsd"].asString)
    }

    @Test fun previousEditionRetainsItsProofAndInspectionCharge() {
        open().next()
        val dir = File(temp.root, "maple-star-v1")
        val json = """{"safe":true,"consistent":true,"scene":true,"framed":true,"bear":null,"objects":[]}"""
        val hash = java.security.MessageDigest.getInstance("SHA-256")
        hash.update("0|$SEED|$json|".toByteArray())
        val proof = Base64.getUrlEncoder().withoutPadding().encodeToString(hash.digest(images.first()))
        assertTrue(File(dir,"0-commit").delete())
        File(dir,"0-review").writeText("$proof\n$json")
        File(dir,"0-bill-inspect").writeText("done 81")
        val restored = open()
        assertEquals(1, restored.count)
        assertArrayEquals(images[0],restored.page(0))
        assertTrue(restored.status().contains("spendMicros=8081 "))
        restored.next()
        assertTrue(open().status().contains("spendMicros=16122 "))
        assertEquals(listOf("draw","plan","draw"), calls)
    }

    @Test fun lostDrawCannotBeRepurchased() = lostResponse("draw", 8041)
    @Test fun lostPlanCannotBeRepurchased() {
        open().next()
        timeout = "plan"
        fails { open().next() }
        assertEquals("pages=1 pending=true spendMicros=8000 unknownPrices=0",open().status())
        open().next()
        assertEquals("pages=2 pending=false spendMicros=16000 unknownPrices=1",open().status())
        assertEquals(1,calls.count { it == "plan" })
        assertTrue(open().details().contains("changes the adventure"))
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
        assertEquals("pages=1 pending=true spendMicros=$total unknownPrices=0", open().status())
    }

    @Test fun losingReadinessBetweenStagesPreservesThePlanAndDrawing() {
        open().next()
        var ready = true
        fails { open().advance(1, { "fake" }, { ready }) { if (it == "drawing") ready = false } }
        assertEquals(1, open().count)
        assertEquals("plan", calls.last())
        open().next()
        assertEquals(2, open().count)
        assertEquals(listOf("draw", "plan", "draw"), calls)
    }

    @Test fun failedNormalizationCanResumeFromPaidRawBytes() {
        fails { open { error("decoder interrupted") }.next() }
        assertEquals("pages=0 pending=false spendMicros=8000 unknownPrices=0", open().status())
        open().next()
        assertArrayEquals(images[0], open().page(0))
        assertEquals(listOf("draw"), calls)
    }

    @Test fun staleAdvanceAndFailedReadinessCannotCharge() {
        val book = open()
        fails { book.next(1) }
        fails { book.advance(0, { "fake" }, { false }, {}) }
        assertTrue(calls.isEmpty())
        book.next()
        fails { book.next(0) }
        assertEquals(listOf("draw"), calls)
    }

    @Test fun unreportedImagePriceDoesNotStopOrInventACharge() {
        drawCost = "null"
        open().next()
        drawCost = "0.008001"
        open().next()
        assertEquals("pages=2 pending=false spendMicros=8042 unknownPrices=1", open().status())
        assertEquals(listOf("draw","plan","draw"), calls)
    }

    @Test fun tamperedImageCannotBeReadOrSentAsReference() {
        val book = open()
        repeat(2) { book.next() }
        val before = calls.toList()
        File(temp.root, "maple-star-v1/1-page").writeBytes(images[0])
        val reopened = open()
        assertEquals(2, reopened.count)
        fails { reopened.page(1) }
        assertArrayEquals(images[0], reopened.page(0))
        fails { reopened.next() }
        assertEquals(before, calls)
    }

    @Test fun persistentInferenceRowsCaptureEveryPaidCallAndReferenceRatherThanCopyImages() {
        val book = open()
        repeat(6) { book.next() }
        val rows = open().inferences()
        assertEquals(11, rows.size)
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
        val plan = records[1]
        assertEquals(2, plan["page"].asInt)
        assertEquals(WRITER_REQUEST_MODEL, plan["model"].asString)
        assertEquals("exacto", plan["route"].asString)
        assertEquals("DeepInfra", plan["provider"].asString)
        assertTrue(plan["prompt"].asJsonArray.first().asJsonObject["content"].asString.contains("8 to 14"))
        assertEquals(SEED, plan["prompt"].asJsonArray.last().asJsonObject["content"].asString)
        assertEquals("Maple carries a tiny golden star beneath a curling fern.", plan["result"].asString)
        assertEquals(41, plan["accountedMicrosUsd"].asInt)
        val draw = records[2]
        assertEquals("black-forest-labs", draw["route"].asString)
        assertEquals(prompts[1], draw["prompt"].asString)
        assertEquals("0-page", draw["reference"].asString)
        assertFalse(draw.has("quoteMicrosUsd"))
        assertEquals("0.008", draw["priceUsd"].asString)
        val image = draw["result"].asJsonObject
        assertEquals("1-raw", image["image"].asString)
        assertEquals(images[1].size, image["bytes"].asInt)
        assertArrayEquals(java.security.MessageDigest.getInstance("SHA-256").digest(images[1]),
            Base64.getDecoder().decode(image["sha256Base64"].asString))
    }

    @Test fun retryCanUseAnotherProviderAndKeepsCredentialsOutOfTheLog() {
        open().next()
        badPlan = answer("Unexpected caption.", "0.0000351").replace("DeepInfra", "fake")
        retryAnswer = answer("Maple tiptoes past the sleeping owl.", "0.000031").replace("DeepInfra", "Together")
        open().next()
        val records = open().inferences(2).map { it.toByteArray().json() }
        assertEquals(listOf("plan", "retry", "draw"), records.map { it["stage"].asString })
        assertEquals(listOf("[redacted]", "Together"), records.take(2).map { it["provider"].asString })
        assertTrue(records.take(2).all { it["route"].asString == "exacto" })
        assertEquals("complete", records.last()["outcome"].asString)
    }

    @Test fun rejectedReplyRetriesOnceAndKeepsBothPricesEvenIfFallbackIsNeeded() {
        open().next()
        badPlan = answer("Unexpected caption.", "0.0000351")
        open().next()
        assertEquals(listOf("draw", "plan", "plan", "draw"), calls)
        val records = open().inferences(2).map { it.toByteArray().json() }
        assertEquals(listOf("plan", "retry", "draw"), records.map { it["stage"].asString })
        for (record in records.take(2)) {
            assertEquals("failed-caption", record["outcome"].asString)
            assertEquals("Unexpected caption.", record["result"].asString)
            assertEquals("0.0000351".toBigDecimal(), record["priceUsd"].asBigDecimal)
            assertEquals(36, record["accountedMicrosUsd"].asInt)
        }
        assertEquals("pages=2 pending=false spendMicros=16072 unknownPrices=0", open().status())
        assertTrue(open().details().contains("changes the adventure"))
    }

    @Test fun recoversCutoffBlankAndRepeatedCaptionWithOnlyOneDrawing() {
        for (failure in listOf("length","blank","repeat")) {
            val n = calls.size
            if (n == 0) open().next()
            val previous = open().details().substringAfterLast("=")
            badPlan = answer(if (failure == "repeat") previous else " ", "0.0002323164")
                .replace("stop", if (failure == "length") "length" else "stop")
            val beat = when (failure) {
                "length" -> "Maple plants a tiny star beneath the lake"
                "blank" -> "Maple sails a pumpkin through the clouds"
                else -> "Maple discovers a library inside a whale"
            }
            retryAnswer = answer(beat, "0.000031")
            open().next()
            assertEquals(listOf("plan", "plan", "draw"), calls.takeLast(3))
            assertTrue(open().details().endsWith(beat))
            assertFalse(open().status().contains("pending=true"))
        }
    }

    @Test fun oldCutoffOnAnotherBranchSettlesOriginalCostAndResumesFromCurrentPicture() {
        repeat(2) { open().next() }
        val dir = File(temp.root, "maple-star-v1")
        File(dir, "2-parent").writeText("0")
        File(dir, "2-bill-plan").writeText("pending")
        val prior = """{"page":3,"stage":"plan","outcome":"failed-finish","finishReason":"length","priceUsd":0.0002323164}"""
        File(dir, "2-inference-plan.json").writeText(prior)
        open().next()
        assertEquals(listOf("draw", "plan", "draw", "plan", "draw"), calls)
        assertEquals(prior, File(dir, "2-inference-plan.json").readText())
        assertEquals(1, open().neighbor(2, false))
        assertEquals("pages=3 pending=false spendMicros=24315 unknownPrices=0", open().status())
    }

    @Test fun interruptedRetryNeverRepeatsTransportOrPurchasesAnExtraImage() {
        open().next()
        badPlan = answer("", "0.000010")
        fails { open().advance(1, { "fake" }, { timeout == "" }) {
            if (it == "retrying") timeout = "plan"
        } }
        assertEquals(listOf("draw", "plan"), calls)
        timeout = ""
        retryAnswer = answer("Maple slides down a rainbow into the garden", "0.000041")
        open().next()
        assertEquals(listOf("draw", "plan", "plan", "draw"), calls)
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
        assertFalse(row.has("reservedMicrosUsd"))
        fails { open().next() }
        assertEquals(listOf(entry), open().inferences())
    }

    @Test fun echoOfKeyOrUnexpectedFieldsDoesNotLeakIntoDiagnostics() {
        open().next()
        badPlan = answer("repeated fake credential", "0.00003").dropLast(1) +
            ""","hidden":"private-data"}"""
        open().next()
        val entry = open().inferences(2).first()
        assertFalse(entry.contains("fake") || entry.contains("private-data"))
        assertEquals("[redacted]", entry.toByteArray().json()["result"].asString)
    }

    @Test fun crashDuringCallLeavesStartedRecordAndBlocksRepurchase() {
        class ProcessDeath : Error()
        val book = open()
        onDraw = {
            val started = open().inferences().last().toByteArray().json()
            assertEquals("started", started["outcome"].asString)
            assertTrue(started["priceUsd"].isJsonNull && started["latencyUs"].isJsonNull)
            throw ProcessDeath()
        }
        assertThrows(ProcessDeath::class.java) { book.next() }
        val reopened = open()
        assertEquals("started", reopened.inferences().last().toByteArray().json()["outcome"].asString)
        fails { reopened.next() }
        assertEquals(listOf("draw"), calls)
    }

    @Test fun corruptDiagnosticDoesNotHideOtherRowsOrChangeBilling() {
        repeat(2) { open().next() }
        val status = open().status()
        val last = open().inferences().last()
        File(temp.root, "maple-star-v1/0-inference-draw.json").writeText("malformed")
        assertEquals("unreadable", open().inferences().first().toByteArray().json()["outcome"].asString)
        assertEquals(last, open().inferences().last())
        assertEquals(status, open().status())
    }

    @Test fun resetStartsANewArchiveAndRetainsThePreviousHistoryAcrossReopen() {
        fun library() = StoryLibrary(temp.root) { id -> MapleBook(temp.root, { it }, router, writer, id) }
        val books = library()
        val first = books.current
        repeat(2) { first.next() }
        val history = first.inferences()
        seeds[2] = moss
        assertTrue(books.reset({ "fake" }, { true }))
        val reopened = library()
        assertEquals(1, reopened.current.storyId)
        assertEquals(1, reopened.current.count)
        assertArrayEquals(images[2], reopened.current.page(0))
        assertEquals("1=$moss", reopened.current.details())
        assertEquals("pages=1 pending=false spendMicros=8041 unknownPrices=0", reopened.current.status())
        val seed = reopened.current.inferences().last().toByteArray().json()
        assertEquals(maplePrompt(moss), seed["prompt"].asString)
        assertEquals("0.008", seed["priceUsd"].asString)
        assertFalse(seed.has("reference"))
        assertEquals(history, reopened.archive(0).inferences())
        reopened.current.next()
        val mossHistory = reopened.current.inferences()
        seeds[4] = pip
        assertTrue(reopened.reset({ "fake" }, { true }))
        val back = library()
        assertEquals(2, back.current.storyId)
        assertArrayEquals(images[4], back.current.page(0))
        assertEquals("1=$pip", back.current.details())
        assertEquals("pages=1 pending=false spendMicros=8041 unknownPrices=0", back.current.status())
        val bunny = back.current.inferences().last().toByteArray().json()
        assertEquals(maplePrompt(pip), bunny["prompt"].asString)
        assertEquals("0.008", bunny["priceUsd"].asString)
        assertFalse(bunny.has("reference"))
        back.current.next()
        assertEquals(listOf("draw", "plan", "draw", "plan", "draw", "plan", "draw", "plan", "draw", "plan", "draw"), calls)
        assertEquals(history, back.archive(0).inferences())
        assertEquals(mossHistory, back.archive(1).inferences())
    }

    @Test fun losingFocusBeforePublicationKeepsCurrentBookAndNextResetCanRecover() {
        fun library() = StoryLibrary(temp.root) { id -> MapleBook(temp.root, { it }, router, writer, id) }
        val books = library()
        assertFalse(books.reset({ error("no seed yet") }, { true }))
        books.current.next()
        seeds[1] = moss
        var active = true
        onDraw = { active = false }
        assertFalse(books.reset({ "fake" }, { active }))
        assertEquals(0, books.current.storyId)
        assertFalse(File(temp.root, "active-story").exists())
        val reopened = library()
        assertEquals(2, reopened.archive(1).inferences().size)
        assertTrue(reopened.reset({ error("reuse prepared seed") }, { true }))
        assertEquals(1, reopened.current.storyId)
        assertArrayEquals(images[1], reopened.current.page(0))
        assertEquals("pages=1 pending=false spendMicros=8041 unknownPrices=0", reopened.current.status())
        assertEquals(listOf("draw", "plan", "draw"), calls)
    }

    @Test fun lostOpeningWriterResponseNeverBuysASecondAttempt() {
        fun library() = StoryLibrary(temp.root) { id -> MapleBook(temp.root, { it }, router, writer, id) }
        library().current.next()
        timeout = "plan"
        fails { library().reset({ "fake" }, { true }) }
        timeout = ""
        fails { library().reset({ "fake" }, { true }) }
        assertEquals(0, library().current.storyId)
        assertEquals(listOf("draw", "plan"), calls)
    }

    @Test fun lostResetResponseKeepsPreviousStoryAndBlocksRepurchaseAcrossRestart() {
        fun library() = StoryLibrary(temp.root) { id -> MapleBook(temp.root, { it }, router, writer, id) }
        library().current.next()
        seeds[1] = moss
        timeout = "draw"
        fails { library().reset({ "fake" }, { true }) }
        timeout = ""
        fails { library().reset({ "fake" }, { true }) }
        assertEquals(0, library().current.storyId)
        assertEquals(listOf("draw", "plan", "draw"), calls)
    }
}
