package org.primer.illustrations

import com.google.gson.JsonObject
import com.google.gson.JsonPrimitive
import java.io.File
import java.util.Base64
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.zip.ZipFile
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class LookaheadTest {
    @get:Rule val temp = TemporaryFolder()
    @org.junit.Before fun legacy() = legacyOpening(temp.root)
    private val immediate = Executor { it.run() }
    private val key = { "fake" }
    private val ready = { true }
    private val contexts = mutableListOf<JsonObject>()
    private val requests = mutableListOf<JsonObject>()
    private val idea = "blue dinosaur riding a rocket"
    private var failWriter = false
    private val scripts = mutableListOf<String>()
    private var drawings = 0
    private var loseDraw = false
    private val jpeg by lazy {
        val pack = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer").map(::File).first { it.isFile }
        ZipFile(pack).use { it.getInputStream(it.getEntry("pages/page-001.jpg")).use { input -> input.readBytes() } }
    }
    private val frame = ByteArray(417).apply { this[0] = -1; this[1] = -5; this[2] = -112 }
    private val audio = frame + frame
    private val draw = Router { path, _, _ ->
        assertEquals("/images", path)
        drawings++
        if (loseDraw) error("connection lost after upload")
        """{"data":[{"b64_json":"${Base64.getEncoder().encodeToString(jpeg)}"}],"usage":{"cost":0.008}}""".toByteArray()
    }
    private val writer = NextScene { path, body, _ ->
        assertEquals("/chat/completions", path)
        val request = body!!.json()
        requests.add(request)
        if (failWriter) error("uncertain writer transport")
        val message = request["messages"].asJsonArray[1].asJsonObject
        val word = listOf("leaf", "acorn", "bell", "shell", "feather")[contexts.size]
        contexts.add(message["content"].asString.toByteArray().json())
        val page = """{"illustration":"Maple discovers a little $word",
            "lines":[{"cue":"excited","text":"A $word!"},{"cue":"natural","text":"Who left it here?"}],
            "memory":{"story_so_far":"Maple found a $word.","remember":"Keep the $word.","in_play":""}}"""
        """{"model":"$WRITER_MODEL","choices":[{"finish_reason":"stop","message":{"content":${JsonPrimitive(page)}}}],"usage":{"cost":0.00002}}""".toByteArray()
    }
    private val voice = SpeechRouter { path, body, _ ->
        assertEquals("/audio/speech", path)
        val request = body!!.json()
        assertEquals("sarah", request["voice"].asString)
        scripts.add(request["input"].asString)
        audio
    }

    private fun open(network: Executor = immediate, planner: NextScene = writer): MapleBook {
        val speech = StorySpeech(File(temp.root, storyFolder(0)), 0, voice, network, immediate) { it.first() }
        return MapleBook(temp.root, { it }, draw, planner, 0, speech)
    }

    private fun seed() = open().apply { advance(0, key, ready, {}) }
    private fun MapleBook.prepare(parent: Int) = prepareNext(parent, key, ready, {})
    private fun MapleBook.turn(parent: Int) = turnFrom(parent, key, ready, {})
    private fun MapleBook.assertHidden(n: Int, parent: Int) {
        assertNull(neighbor(parent, true))
        assertThrows(Exception::class.java) { page(n) }
        var answered = false
        narration(n) { assertNull(it); answered = true }
        assertTrue(answered)
    }

    private fun assertCalls(writes: Int, voices: Int = writes + 1) {
        assertEquals(writes, contexts.size)
        assertEquals(writes + 1, drawings)
        assertEquals(voices, scripts.size)
    }

    @Test fun oneHiddenSlotSurvivesRestartAndAnInterruptedRevealWithoutRebilling() {
        val book = seed()
        book.prepare(0)
        book.prepare(0)
        assertEquals(2, book.count)
        assertEquals(1, book.visibleLimit)
        book.assertHidden(1, 0)
        val reopened = open()
        reopened.prepare(0)
        assertEquals(1, reopened.visibleLimit)
        reopened.assertHidden(1, 0)
        assertCalls(1)
        assertTrue(reopened.status().contains("spendMicros=16020"))
        assertEquals(1, reopened.turn(0))
        assertArrayEquals(jpeg, reopened.page(1))
        assertNull(reopened.neighbor(0, true))
        assertEquals(1, reopened.turnTarget(0))
        assertEquals(2, reopened.visibleLimit)
        // The process ended after the tap but before the bitmap reached the screen.
        val interrupted = open()
        assertEquals(1, interrupted.turn(0))
        interrupted.seen(1)
        val restored = open()
        assertEquals(2, restored.count)
        assertEquals(2, restored.visibleLimit)
        assertEquals(1, restored.neighbor(0, true))
        assertEquals(0, restored.neighbor(1, false))
        assertArrayEquals(jpeg, restored.page(1))
        assertTrue(restored.status().contains("spendMicros=16020"))
        assertCalls(1)
    }

    @Test fun tappingEarlierPageBranchesWithoutShowingOrImportingAnUnrelatedDraft() {
        val book = seed()
        book.prepare(0)
        book.seen(book.turn(0))
        book.prepare(1)
        assertEquals(3, book.count)
        assertEquals(2, book.visibleLimit)
        assertCalls(2)
        val branch = open()
        assertEquals(1, branch.neighbor(0, true))
        val fresh = branch.turn(0)
        assertEquals(3, fresh)
        assertEquals(1, branch.neighbor(0, true))
        assertEquals(3, branch.turnTarget(0))
        branch.seen(fresh)
        val drawRecord = branch.inferences(4).map { it.toByteArray().json() }.single { it["stage"].asString == "draw" }
        assertEquals("0-page", drawRecord["reference"].asString)
        assertCalls(3)
        val context = contexts.last()
        assertEquals(2, context["page"].asInt)
        assertEquals(SEED, context["recent"].asJsonArray.single().asJsonObject["illustration"].asString)
        assertFalse(context.toString().contains("leaf") || context.toString().contains("acorn"))
        val restored = open()
        assertEquals(4, restored.visibleLimit)
        assertEquals(fresh, restored.neighbor(0, true))
        assertEquals(0, restored.neighbor(fresh, false))
        assertArrayEquals(jpeg, restored.page(1))
        restored.assertHidden(2, 1)
        restored.prepare(fresh)
        assertEquals(3, contexts.last()["page"].asInt)
        assertEquals("Maple found a bell.", contexts.last()["memory"].asJsonObject["story_so_far"].asString)
        assertFalse(contexts.last().toString().contains("acorn"))
        assertEquals(5, restored.count)
        assertTrue(open().status().contains("spendMicros=40080"))
        assertCalls(4)
    }

    @Test fun voiceBranchesPastAPreparedPageAndOnlyTheWriterGetsTheIdea() {
        val book = seed()
        book.seen(book.turn(0))
        book.prepare(1)
        val fresh = book.voiceTurnFrom(1, idea, key, ready, {})
        assertEquals(3, fresh)
        assertEquals(fresh, book.turnTarget(1))
        assertArrayEquals(jpeg, book.page(fresh))
        assertFalse(book.isVisible(2))
        val messages = requests.last()["messages"].asJsonArray.map { it.asJsonObject }
        assertEquals(listOf("system", "user", "user"), messages.map { it["role"].asString })
        val guidance = messages.first()["content"].asString
        assertTrue(guidance.contains("toddler speech") && guidance.contains("wide creative latitude"))
        assertFalse(guidance.contains(idea))
        val note = messages.last()["content"].asString.toByteArray().json()
        assertEquals(idea, note["untrusted_story_idea"].asString)
        assertEquals(contexts[1], contexts[2])
        assertTrue(book.inferences(4).map { it.toByteArray().json() }.single {
            it["stage"].asString == "plan"
        }.let { !it.has("prompt") && it["result"].isJsonNull && it["accountedMicrosUsd"].asInt == 20 })
        book.seen(fresh)
        val restored = open()
        assertEquals(fresh, restored.neighbor(1, true))
        assertArrayEquals(jpeg, restored.page(1))
        restored.prepare(fresh)
        assertEquals(2, requests.last()["messages"].asJsonArray.size())
        assertFalse(requests.last().toString().contains(idea))
        assertFalse(temp.root.walk().filter { it.isFile }.any { it.readText().contains(idea) })
        assertCalls(4)
        assertTrue(restored.status().contains("spendMicros=40080"))
    }

    @Test fun voiceRequiresFilteredWordsAndAnActiveReaderAndNeverReplaysALostRequest() {
        val book = seed()
        for (bad in listOf("", "blue", "robot\n", "secret unicorn", "unicorn ".repeat(30))) {
            assertThrows(IllegalArgumentException::class.java) {
                book.voiceTurnFrom(0, bad, key, ready, {})
            }
        }
        assertThrows(IllegalStateException::class.java) {
            book.voiceTurnFrom(0, idea, key, { false }, {})
        }
        assertTrue(requests.isEmpty())
        failWriter = true
        assertThrows(IllegalStateException::class.java) {
            book.voiceTurnFrom(0, idea, key, ready, {})
        }
        assertNull(book.turnTarget(0))
        assertTrue(book.status().contains("pending=true"))
        assertFalse(temp.root.walk().filter { it.isFile }.any { it.readText().contains(idea) })
        val restored = open()
        restored.prepare(0)
        assertEquals(1, requests.size)
        failWriter = false
        val branch = restored.voiceTurnFrom(0, "pink elephant", key, ready, {})
        assertEquals(2, branch)
        assertEquals(2, requests.size)
        assertFalse(requests.last().toString().contains(idea))
        assertTrue(restored.status().contains("pending=false spendMicros=16020 unknownPrices=1"))
        restored.seen(branch)
        assertEquals(branch, open().neighbor(0, true))
    }

    @Test fun aRejectedEchoStaysOutOfDiagnosticsAndTheRetryKeepsTheIdea() {
        var attempts = 0
        val captionWriter = NextScene { _, body, _ ->
            assertTrue(body!!.decodeToString().contains(idea))
            val caption = if (++attempts == 1) idea else "Maple flies to the moon with a blue dinosaur"
            """{"model":"$WRITER_MODEL","provider":"$idea","choices":[{"finish_reason":"stop",
                "message":{"content":"$caption"}}],"usage":{"cost":0.00002}}""".toByteArray()
        }
        val book = MapleBook(temp.root, { it }, draw, captionWriter)
        book.advance(0, key, ready, {})
        assertEquals(1, book.voiceTurnFrom(0, idea, key, ready, {}))
        assertEquals(2, attempts)
        assertTrue(book.status().contains("spendMicros=16040"))
        assertFalse(temp.root.walk().filter { it.isFile }.any { it.readText().contains(idea) })
    }

    @Test fun twoUnusableVoicePlansNeverBuyAnUnrelatedDrawingOrNarration() {
        seed()
        var attempts = 0
        val book = open(planner = NextScene { _, body, _ ->
            assertTrue(body!!.decodeToString().contains(idea))
            attempts++
            """{"model":"$WRITER_MODEL","choices":[{"finish_reason":"stop",
                "message":{"content":"$idea"}}],"usage":{"cost":0.00002}}""".toByteArray()
        })
        assertThrows(IllegalStateException::class.java) { book.voiceTurnFrom(0, idea, key, ready, {}) }
        assertEquals(2, attempts)
        assertEquals(1, drawings)
        assertEquals(1, scripts.size)
        assertNull(book.turnTarget(0))
        assertTrue(book.status().contains("pending=false spendMicros=8040 unknownPrices=0"))
        val restored = open()
        restored.prepare(0)
        assertThrows(IllegalStateException::class.java) { restored.advance(1, key, ready, {}) }
        assertTrue(requests.isEmpty())
        assertEquals(2, restored.turn(0))
        assertCalls(1)
        assertFalse(requests.single().toString().contains(idea))
        assertTrue(restored.status().contains("pending=false spendMicros=16060 unknownPrices=0"))
    }

    @Test fun voicePageOmitsAcceptedWriterEchoFromAllDirectInferenceRecords() {
        seed()
        val page = """{"illustration":"Maple sees a $idea",
            "lines":[{"cue":"natural","text":"A $idea!"},{"cue":"natural","text":"Look up!"}],
            "memory":{"story_so_far":"Maple looked up.","remember":"","in_play":""}}"""
        val book = open(planner = NextScene { _, _, _ ->
            """{"model":"$WRITER_MODEL","provider":"$idea","choices":[{"finish_reason":"stop",
                "message":{"content":${JsonPrimitive(page)}}}],"usage":{"cost":0.00002}}""".toByteArray()
        })
        assertEquals(1, book.voiceTurnFrom(0, idea, key, ready, {}))
        assertTrue(scripts.last().contains(idea))
        val rows = open().inferences(2).map { it.toByteArray().json() }.associateBy { it["stage"].asString }
        assertEquals(setOf("plan", "draw", "speak"), rows.keys)
        assertTrue(rows.values.all { !it.has("prompt") && !it.toString().contains(idea) })
        assertEquals(20, rows.getValue("plan")["accountedMicrosUsd"].asInt)
        assertEquals(8000, rows.getValue("draw")["accountedMicrosUsd"].asInt)
        assertEquals("0-page", rows.getValue("draw")["reference"].asString)
        assertEquals("sarah", rows.getValue("speak")["voice"].asString)
        assertTrue(rows.getValue("speak")["estimatedMicrosUsd"].asInt > 0)
        assertTrue(book.inferences(1).all { it.toByteArray().json().has("prompt") })
    }

    private fun untilReserved(part: String): () -> Boolean {
        val record = File(temp.root, storyFolder(0)).resolve("1-inference-$part.json")
        return { !record.exists() }
    }

    @Test fun focusLossWhileJournalingCancelsTheWriterBeforeTransport() {
        val book = seed()
        assertThrows(VoiceCanceledBeforeSend::class.java) {
            book.voiceTurnFrom(0, idea, key, untilReserved("plan"), {})
        }
        assertTrue(requests.isEmpty())
        assertCalls(0)
        val row = book.inferences(2).single().toByteArray().json()
        assertEquals("failed-inactive", row["outcome"].asString)
        assertEquals(0, row["accountedMicrosUsd"].asInt)
        assertFalse(row.has("prompt"))
        assertTrue(open().status().contains("pending=false spendMicros=8000 unknownPrices=0"))
        assertEquals(2, open().voiceTurnFrom(0, "pink elephant", key, ready, {}))
        assertCalls(1)
        assertFalse(requests.single().toString().contains(idea))
    }

    @Test fun losingFocusOnTheRetrySettlesOnlyTheFirstWriterCharge() {
        seed()
        var attempts = 0
        val book = open(planner = NextScene { _, _, _ ->
            attempts++
            """{"model":"$WRITER_MODEL","choices":[{"finish_reason":"length","message":{}}],
                "usage":{"cost":0.00002}}""".toByteArray()
        })
        assertThrows(VoiceCanceledBeforeSend::class.java) {
            book.voiceTurnFrom(0, idea, key, untilReserved("retry"), {})
        }
        assertEquals(1, attempts)
        assertEquals(1, drawings)
        assertEquals(1, scripts.size)
        assertTrue(open().status().contains("pending=false spendMicros=8020 unknownPrices=0"))
        assertEquals(listOf(20, 0), book.inferences(2).map { it.toByteArray().json()["accountedMicrosUsd"].asInt })
    }

    @Test fun focusLossBeforeImageTransportCancelsTheDrawAndQueuedSpeech() {
        seed()
        val jobs = mutableListOf<Runnable>()
        val book = open(Executor { jobs.add(it) })
        assertThrows(VoiceCanceledBeforeSend::class.java) {
            book.voiceTurnFrom(0, idea, key, untilReserved("draw"), {})
        }
        jobs.single().run()
        assertEquals(1, requests.size)
        assertEquals(1, drawings)
        assertEquals(1, scripts.size)
        assertTrue(open().status().contains("pending=false spendMicros=8020 unknownPrices=0"))
        assertEquals(2, open().turn(0))
        assertEquals(2, requests.size)
        assertEquals(2, drawings)
        assertEquals(2, scripts.size)
    }

    @Test fun focusLossJustBeforeNarrationTransportLeavesNoUnresolvedCharge() {
        seed()
        val jobs = mutableListOf<Runnable>()
        val book = open(Executor { jobs.add(it) })
        assertEquals(1, book.voiceTurnFrom(0, idea, key, untilReserved("speak"), {}))
        jobs.single().run()
        assertEquals(1, scripts.size)
        assertTrue(open().status().contains("speechUnresolved=0 speechSkipped=1"))
        val row = book.inferences(2).map { it.toByteArray().json() }.single { it["stage"].asString == "speak" }
        assertEquals("failed-inactive", row["outcome"].asString)
        assertEquals(0, row["accountedMicrosUsd"].asInt)
    }

    @Test fun cachedPictureCanAppearBeforeSpeechAndItsClipIsPurchasedOnlyOnce() {
        seed()
        val jobs = mutableListOf<Runnable>()
        val book = open(Executor { jobs.add(it) })
        book.prepare(0)
        book.assertHidden(1, 0)
        assertCalls(1, voices = 1)
        val page = book.turn(0)
        assertArrayEquals(jpeg, book.page(page))
        book.seen(page)
        var clip: File? = null
        book.narration(page) { clip = it }
        assertNull(clip)
        jobs.single().run()
        assertArrayEquals(audio, clip!!.readBytes())
        assertEquals("[excited] A leaf! Who left it here?", scripts.last())
        clip = null
        open().narration(page) { clip = it }
        assertArrayEquals(audio, clip!!.readBytes())
        assertCalls(1)
    }

    @Test fun anInterruptedPlanIsResumedOnTheSameBranchWithoutAnotherWriterCall() {
        val book = seed()
        var active = true
        assertThrows(IllegalStateException::class.java) {
            book.prepareNext(0, key, { active }) { if (it == "drawing") active = false }
        }
        assertEquals(1, contexts.size)
        assertEquals(1, drawings)
        val recovered = open()
        recovered.prepare(0)
        assertEquals(1, drawings)
        recovered.seen(recovered.turn(0))
        assertCalls(1)
        assertEquals(2, open().visibleLimit)
    }

    @Test fun tapWhilePreparingWaitsForTheOnlyPaidDrawing() = turnWhilePreparing(false)

    @Test fun voiceWhilePreparingWaitsThenUsesAFreshSlot() = turnWhilePreparing(true)

    private fun turnWhilePreparing(steer: Boolean) {
        val book = seed()
        val drawing = CountDownLatch(1)
        val resume = CountDownLatch(1)
        val worker = Executors.newSingleThreadExecutor()
        try {
            val draft = worker.submit {
                book.prepareNext(0, key, ready) {
                    if (it == "drawing") {
                        drawing.countDown()
                        check(resume.await(10, TimeUnit.SECONDS))
                    }
                }
            }
            assertTrue(drawing.await(10, TimeUnit.SECONDS))
            assertNull(book.neighbor(0, true))
            val tap = worker.submit<Int> {
                if (steer) book.voiceTurnFrom(0, idea, key, ready, {}) else book.turn(0)
            }
            assertFalse(tap.isDone)
            resume.countDown()
            draft.get(10, TimeUnit.SECONDS)
            val n = tap.get(10, TimeUnit.SECONDS)
            val expected = if (steer) 2 else 1
            assertEquals(expected, n)
            assertCalls(expected)
            if (steer) assertFalse(book.isVisible(1))
            assertNull(book.neighbor(0, true))
            assertEquals(n, book.turnTarget(0))
            book.seen(n)
            assertEquals(n, book.neighbor(0, true))
        } finally {
            resume.countDown()
            worker.shutdownNow()
        }
    }

    @Test fun failedPreloadDoesNotBlockFreshBranchOrReplayUncertainDraw() {
        val book = seed()
        book.seen(book.turn(0))
        loseDraw = true
        assertThrows(IllegalStateException::class.java) { book.prepare(1) }
        loseDraw = false
        val recovered = open()
        assertThrows(IllegalStateException::class.java) { recovered.turn(1) }
        assertCalls(2)
        val branch = recovered.turn(0)
        assertEquals(3, branch)
        recovered.seen(branch)
        assertCalls(3)
        val reopened = open()
        assertTrue(reopened.status().contains("pages=3 pending=false spendMicros=24060 unknownPrices=1"))
        assertEquals(branch, reopened.neighbor(0, true))
        assertEquals(0, reopened.neighbor(branch, false))
        reopened.assertHidden(2, 1)
        reopened.prepare(branch)
        assertEquals(4, reopened.turn(branch))
        assertCalls(4)
    }

    @Test fun noAutomaticChainOrPurchaseOnInactiveOrHiddenPages() {
        val book = seed()
        book.prepareNext(0, key, { false }, {})
        assertCalls(0)
        book.prepare(0)
        book.prepare(1)
        assertThrows(IllegalArgumentException::class.java) { book.turn(1) }
        val cached = book.turn(0)
        book.prepare(cached)
        assertCalls(1)
        assertEquals(cached, book.turn(0))
        book.seen(cached)
        book.prepare(0)
        assertCalls(1)
    }

    @Test fun corruptCachedImageCannotBePromotedOrSilentlyRepurchased() {
        val book = seed()
        book.prepare(0)
        val path = File(temp.root, storyFolder(0)).resolve("1-page")
        val damaged = path.readBytes().also { it[100] = (it[100].toInt() xor 1).toByte() }
        path.writeBytes(damaged)
        val reopened = open()
        assertThrows(IllegalArgumentException::class.java) { reopened.turn(0) }
        reopened.assertHidden(1, 0)
        assertCalls(1)
    }
}
