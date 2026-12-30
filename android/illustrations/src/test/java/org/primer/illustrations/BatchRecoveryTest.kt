package org.primer.illustrations

import com.google.gson.JsonPrimitive
import java.io.File
import java.util.Base64
import java.util.concurrent.Executor
import java.util.zip.ZipFile
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** Reopen real journals after partial writes. All transports are fakes. */
class BatchRecoveryTest {
    @get:Rule val temp = TemporaryFolder()
    private val dir get() = temp.root.resolve(storyFolder(0))
    private val key = { "fake-secret" }
    private val active = { true }
    private val direct = Executor { it.run() }
    private val requests = mutableListOf<String>()
    private val pictures = mutableListOf<String>()
    private val voices = mutableListOf<String>()
    private var unpriced = false
    private var reject = 0
    private val jpeg by lazy {
        val source = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer")
            .map(::File).first { it.isFile }
        ZipFile(source).use { it.getInputStream(it.getEntry("pages/page-001.jpg")).use { page -> page.readBytes() } }
    }

    private val writer = NextScene { path, body, _ ->
        assertEquals("/chat/completions", path)
        val request = requireNotNull(body).decodeToString()
        val action = listOf("finds", "lifts", "carries", "hides")[requests.size]
        requests.add(request)
        val hero = if ("Moss, a friendly teal dinosaur" in request) "Moss" else "Maple"
        val friends = if ("more bears" in request) " beside more bears" else ""
        val objects = "drum hat pear shell stone bell book spoon leaf sock".split(" ")
        val text = objects.joinToString(",", "{\"pages\":[", "]}") {
            val scene = "$hero $action a little $it$friends"
            """{"illustration":"$scene","lines":[{"cue":"natural","text":"$scene."}],
               "memory":{"story_so_far":"$scene.","remember":"","in_play":""}}"""
        }
        val reply = if (reject > 0) {
            reject--
            """{"model":"$BATCH_WRITER_MODEL","choices":[{"finish_reason":"stop","message":{"content":"{}"}}],
               "usage":{"cost":0.00002}}"""
        } else if (unpriced) {
            """{"model":"$BATCH_WRITER_MODEL","choices":[{"finish_reason":"length","message":{"content":"{"}}]}"""
        } else {
            """{"model":"$BATCH_WRITER_MODEL","choices":[{"finish_reason":"stop","message":{"content":${JsonPrimitive(text)}}}],
               "usage":{"cost":0.00002}}"""
        }
        reply.toByteArray()
    }
    private val draw = Router { path, body, _ ->
        assertEquals("/images", path)
        pictures.add(requireNotNull(body).json()["prompt"].asString)
        """{"data":[{"b64_json":"${Base64.getEncoder().encodeToString(jpeg)}"}],"usage":{"cost":0.008}}""".toByteArray()
    }
    private val speaker = SpeechRouter { path, body, _ ->
        assertEquals("/audio/speech", path)
        voices.add(requireNotNull(body).json()["input"].asString)
        val frame = ByteArray(417).apply { this[0] = -1; this[1] = -5; this[2] = -112 }
        frame + frame
    }

    private fun open(id: Int = 0) = MapleBook(temp.root, { it }, draw, writer, id,
        StorySpeech(temp.root.resolve(storyFolder(id)), id, speaker, direct, direct) { it.first() }, tenPages = true)
    private fun library() = StoryLibrary(temp.root, ::open)
    private fun MapleBook.start() = advance(0, key, active, {})
    private fun MapleBook.turn(from: Int) = turnFrom(from, key, active, {}).also { seen(it) }

    // Stop the first notes write, after plan-set or shared receipt and before scene.
    private fun interrupt(slot: Int, action: () -> Unit) {
        val blocker = dir.resolve("$slot-story.new")
        check(blocker.mkdirs())
        try {
            assertThrows(java.io.IOException::class.java) { action() }
        } finally {
            check(blocker.delete())
        }
        assertFalse(dir.resolve("$slot-scene").exists())
        assertFalse(dir.resolve("$slot-bill-draw").exists())
        assertFalse(dir.resolve("$slot-bill-speak").exists())
    }

    @Test fun tenPageArchiveUsesItsVerifiedPlanAndStopsOnDamage() {
        val book = open()
        book.start()
        for (parent in 0..8) book.turn(parent)
        for (archive in listOf(book, open())) {
            for (slot in 0..9) assertEquals(slot == 9, archive.isSetEnd(slot))
        }
        dir.resolve("0-plan-set").appendText("!")
        val damaged = open()
        assertTrue(damaged.isVisible(0))
        assertTrue(damaged.isSetEnd(0))
        assertTrue(damaged.isSetEnd(1))
        assertEquals(1, requests.size)
    }

    @Test fun interruptedSharedMemberUsesOwnerWithoutBuyingAnotherPlan() {
        val first = open()
        first.start()
        interrupt(1) { first.turn(0) }
        val bill = dir.resolve("1-bill-plan")
        assertEquals("shared 0", bill.readText())
        assertEquals(1, open().turn(0))
        assertEquals("shared 0", bill.readText())
        assertFalse(dir.resolve("1-bill-retry").exists())
        assertFalse(dir.resolve("1-plan-set").exists())
        assertEquals("Maple finds a little hat", dir.resolve("1-scene").readText())
        assertEquals(2, open().turn(1))
        assertEquals(1, requests.size)
        assertEquals(3, pictures.size)
        assertEquals("Maple finds a little hat.", voices[1])
        assertTrue(open().status().contains("pending=false spendMicros=24020 unknownPrices=0"))
    }

    @Test fun interruptedBranchOwnerRestoresItsExactPlanAndKeepsUnknownCharge() {
        val first = open()
        first.start()
        assertEquals(1, first.turn(0))
        // A second tap from the opening forks a new batch at slot 2.
        interrupt(2) { first.turn(0) }
        assertTrue(dir.resolve("2-plan-set").isFile)
        val bill = dir.resolve("2-bill-plan")
        assertEquals("pending", bill.readText())
        assertEquals(2, open().turn(0))
        assertEquals("unknown", bill.readText())
        assertEquals("Maple lifts a little drum", dir.resolve("2-scene").readText())
        assertEquals(3, open().turn(2))
        assertEquals("shared 2", dir.resolve("3-bill-plan").readText())
        assertEquals(2, requests.size)
        assertEquals(4, pictures.size)
        assertEquals(listOf("Maple lifts a little drum.", "Maple lifts a little hat."), voices.takeLast(2))
        assertTrue(open().status().contains("pending=false spendMicros=32020 unknownPrices=1"))
    }

    @Test fun interruptedOpeningRestoresItsFirstPageAndTailWithoutAnotherWriter() {
        val first = open()
        interrupt(0) { first.start() }
        assertTrue(dir.resolve("0-plan-set").isFile)
        assertEquals("pending", dir.resolve("0-bill-plan").readText())
        open().start()
        assertEquals("unknown", dir.resolve("0-bill-plan").readText())
        assertEquals(1, open().turn(0))
        assertEquals(1, requests.size)
        assertEquals(2, pictures.size)
        assertEquals(listOf("Maple finds a little drum.", "Maple finds a little hat."), voices)
        assertTrue(open().status().contains("pending=false spendMicros=16000 unknownPrices=1"))
    }

    @Test fun unpricedRejectionNeverAuthorizesRetryEvenAfterRestart() {
        unpriced = true
        assertThrows(Exception::class.java) { open().start() }
        assertEquals("unknown", dir.resolve("0-bill-plan").readText())
        unpriced = false
        assertThrows(Exception::class.java) { open().start() }
        assertEquals(1, requests.size)
        assertFalse(dir.resolve("0-bill-retry").exists())
        assertFalse(library().reset(key, active))
        assertTrue(pictures.isEmpty() && voices.isEmpty())
    }

    @Test fun exhaustedInitialSetupAllowsExplicitResetOnlyAndPreservesStoryZero() {
        reject = 2
        assertThrows(IllegalStateException::class.java) { library().current.start() }
        val logs = open().inferences()
        assertEquals(2, requests.size)
        assertFalse(library().reset(key, { false }))
        assertThrows(IllegalStateException::class.java) { library().current.start() }
        assertEquals(2, requests.size)
        assertTrue(library().reset(key, active))
        val restored = library()
        assertEquals(1, restored.current.storyId)
        assertTrue(restored.current.details().contains("Moss"))
        assertEquals(logs, restored.archive(0).inferences())
        assertTrue(restored.archive(0).status().contains("pages=0 pending=false spendMicros=40"))
        assertEquals(3, requests.size)
        assertEquals(1, pictures.size)
        assertEquals(1, voices.size)
    }

    @Test fun exhaustedForegroundBatchNeedsAnotherTapAndKeepsBothCharges() {
        val first = open()
        first.start()
        assertEquals(1, first.turn(0))
        reject = 2
        assertThrows(IllegalStateException::class.java) { first.turn(0) }
        val logs = first.inferences(3)
        assertEquals(3, requests.size)
        assertEquals(2, pictures.size)
        assertFalse(dir.resolve("2-abandoned").exists())
        val bill = dir.resolve("2-bill-retry")
        for (invalid in listOf("pending", "unknown", "done 99")) {
            bill.writeText(invalid)
            assertThrows(IllegalStateException::class.java) { open().turn(0) }
            assertFalse(dir.resolve("2-abandoned").exists())
            assertEquals(3, requests.size)
        }
        bill.writeText("done 20")
        assertEquals(3, open().turn(0))
        assertTrue(dir.resolve("2-abandoned").isFile)
        val restored = open()
        assertEquals(logs, restored.inferences(3))
        assertEquals(3, restored.neighbor(0, true))
        assertEquals(0, restored.neighbor(1, false))
        assertEquals(4, requests.size)
        assertEquals(3, voices.size)
        assertTrue(restored.status().contains("pages=3 pending=false spendMicros=24080 unknownPrices=0"))
    }

    @Test fun acceptedRetryInterruptedBeforeSceneIsRecoveredInsteadOfAbandoned() {
        val first = open()
        first.start()
        first.turn(0)
        reject = 1
        interrupt(2) { first.turn(0) }
        assertEquals(2, open().turn(0))
        assertFalse(dir.resolve("2-abandoned").exists())
        assertEquals(3, requests.size)
        assertEquals("unknown", dir.resolve("2-bill-retry").readText())
    }

    @Test fun laterOrdinaryWriterAndMediaLogsDoNotExposeDirectedContext() {
        val first = open()
        first.start()
        val branch = first.voiceTurnFrom(0, "more bears", key, active, {})
        first.seen(branch)
        assertEquals(1, branch)
        val continued = open()
        // Exhaust the directed batch, then reopen before the first ordinary writer call.
        for (n in 2..10) assertEquals(n, continued.turn(n - 1))
        assertEquals(11, open().turn(10))
        assertEquals(12, open().turn(11))
        assertEquals(3, requests.size)
        assertTrue("more bears" in requests.last())
        assertFalse("untrusted_story_idea" in requests.last())
        assertTrue(pictures.last().contains("more bears") && voices.last().contains("more bears"))
        val archive = open()
        for (slot in listOf(1, 2, 10, 11, 12)) {
            val logs = archive.inferences(slot + 1)
            val stages = logs.map { it.toByteArray().json()["stage"].asString }
            assertEquals(if (slot == 1 || slot == 11) listOf("plan", "draw", "speak")
                         else listOf("draw", "speak"), stages)
            assertTrue("Unredacted slot $slot", logs.none { "more bears" in it || "\"prompt\"" in it })
        }
    }
}
