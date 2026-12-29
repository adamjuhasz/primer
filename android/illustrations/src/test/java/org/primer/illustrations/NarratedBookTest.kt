package org.primer.illustrations

import com.google.gson.JsonObject
import com.google.gson.JsonPrimitive
import java.io.File
import java.util.Base64
import java.util.concurrent.Executor
import java.util.zip.ZipFile
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class NarratedBookTest {
    @get:Rule val temp = TemporaryFolder()
    private val immediate = Executor { it.run() }
    private val requests = mutableListOf<JsonObject>()
    private val contexts = mutableListOf<JsonObject>()
    private val choices = mutableListOf<List<String>>()
    private val jpeg by lazy {
        val pack = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer").map(::File).first { it.isFile }
        ZipFile(pack).use { it.getInputStream(it.getEntry("pages/page-001.jpg")).use { input -> input.readBytes() } }
    }
    private val frame = ByteArray(417).apply { this[0] = -1; this[1] = -5; this[2] = -112 }
    private val audio = frame + frame
    private var failSpeech = false
    private var failImage = false
    private val openings = mutableListOf<String>()
    private var word = "acorn"
    private val draw = Router { path, body, _ ->
        assertEquals("/images", path)
        val prompt = body!!.json()["prompt"].asString
        assertFalse(prompt.contains("private note"))
        if (failImage) error("No image response")
        """{"data":[{"b64_json":"${Base64.getEncoder().encodeToString(jpeg)}"}],"usage":{"cost":0.008}}""".toByteArray()
    }
    private val writer = NextScene { path, body, _ ->
        assertEquals("/chat/completions", path)
        val request = body!!.json()
        val context = request["messages"].asJsonArray.last().asJsonObject["content"].asString.toByteArray().json()
        contexts.add(context)
        val hero = context["hero"].asString.substringBefore(',')
        val word = if (context["page"].asInt == 1) {
            assertEquals(setOf("hero", "page"), context.keySet())
            assertFalse(request.toString().contains("golden star") || request.toString().contains("blue bubble"))
            assertTrue(request.toString().contains("entirely new story"))
            openings.removeFirstOrNull() ?: when (hero) {
                "Maple" -> "drum"
                "Moss" -> "sled"
                else -> "boat"
            }
        } else this.word
        val text = """{"illustration":"$hero picks up a small $word",
            "lines":[{"text":"Look, $hero, a $word!","cue":"excited"},{"text":"An adventure!","cue":"whispering"}],
            "memory":{"story_so_far":"$hero found a $word.","remember":"A private note","in_play":""}}"""
        """{"model":"$WRITER_MODEL","choices":[{"finish_reason":"stop","message":{"content":${JsonPrimitive(text)}}}],"usage":{"cost":0.00002}}""".toByteArray()
    }
    private val voice = SpeechRouter { path, body, key ->
        assertEquals("fake", key)
        assertEquals("/audio/speech", path)
        val data = body!!.json()
        assertFalse(data["input"].asString.contains("private note"))
        requests.add(data)
        if (failSpeech) error("Lost reply")
        audio
    }

    private fun open(id: Int = 0, network: Executor = immediate): MapleBook {
        val dir = File(temp.root, storyFolder(id))
        val speech = StorySpeech(dir, id, voice, network, immediate) { eligible ->
            choices.add(eligible)
            eligible.last()
        }
        return MapleBook(temp.root, { it }, draw, writer, id, speech)
    }
    private fun MapleBook.next(from: Int = count - 1) = advanceFrom(count, from, { "fake" }, { true }, {})
    private fun MapleBook.read(n: Int): File? {
        var result: File? = null
        narration(n) { result = it }
        return result
    }

    @Test fun seedVoiceSurvivesRestartsBranchesAndPreparedResets() {
        fun library() = StoryLibrary(temp.root) { open(it) }
        val root = library()
        root.current.next()
        open().next()
        word = "leaf"
        open().next(0)
        assertEquals(1, choices.size)
        assertEquals(listOf("sarah", "george", "lily"), choices[0])
        assertEquals(listOf("lily","lily","lily"), requests.map { it["voice"].asString })
        assertEquals("[excited] Look, Maple, a leaf! An adventure!", requests.last()["input"].asString)
        assertEquals(2, contexts.last()["page"].asInt)
        assertFalse(contexts.last().toString().contains("acorn"))
        val restarted = library()
        assertArrayEquals(audio, restarted.current.read(2)!!.readBytes())
        assertEquals(3, requests.size)
        assertTrue(restarted.reset({ "fake" }, { true }))
        assertEquals("george", requests.last()["voice"].asString)
        assertFalse("lily" in choices.last())
        assertTrue(requests.last()["input"].asString.contains("Moss"))
        val active = library()
        assertEquals(1, active.current.storyId)
        active.current.next()
        assertEquals("george", requests.last()["voice"].asString)
        assertTrue(active.reset({ "fake" }, { true }))
        assertFalse("george" in choices.last())
        assertEquals(3, choices.size)
        assertEquals("lily", requests.last()["voice"].asString)
        assertEquals(6, requests.size)
        assertTrue(active.current.status().contains("narrator=lily"))
        assertTrue(active.current.inferences().any { it.contains("eleven-v4-turbo") })
    }

    @Test fun rejectsRecycledOpeningAcrossHeroesAndKeepsOnlyTheNewBooksNotes() {
        fun library() = StoryLibrary(temp.root) { open(it) }
        val books = library()
        books.current.next()
        assertTrue(books.reset({ "fake" }, { true }))
        assertTrue(books.reset({ "fake" }, { true }))
        assertTrue(books.current.details().contains("Pip"))
        assertTrue(contexts.last()["hero"].asString.contains("bunny"))
        openings.addAll(listOf("boat", "trumpet"))
        assertTrue(books.reset({ "fake" }, { true }))
        assertEquals(5, contexts.size)
        assertEquals(4, requests.size)
        assertTrue(books.current.status().contains("spendMicros=8040"))
        assertTrue(books.current.details().contains("Maple picks up a small trumpet"))
        assertTrue(library().archive(0).details().contains("drum"))
        library().current.next()
        assertEquals("Maple found a trumpet.", contexts.last()["memory"].asJsonObject["story_so_far"].asString)
        assertFalse(contexts.last().toString().contains("boat"))
    }

    private fun library() = StoryLibrary(temp.root) { open(it) }

    private fun rejectOpening() {
        openings.addAll(listOf("drum", "drum"))
        assertThrows(IllegalStateException::class.java) { library().reset({ "fake" }, { true }) }
        assertEquals(0, library().current.storyId)
        assertEquals(1, requests.size)
    }

    @Test fun twoRejectedOpeningsStayArchivedAndOnlyAnExplicitResetStartsANewJournal() {
        library().current.next()
        rejectOpening()
        val failed = library().archive(1).inferences()
        assertEquals(2, failed.size)
        assertTrue(library().archive(1).status().contains("pages=0 pending=false spendMicros=40"))
        assertEquals(3, contexts.size)
        assertFalse(library().reset({ error("inactive") }, { false }))
        assertFalse(temp.root.resolve(storyFolder(2)).exists())
        val retry = library()
        assertTrue(retry.reset({ "fake" }, { true }))
        assertEquals(2, retry.resetStoryId)
        assertEquals(2, library().current.storyId)
        assertTrue(retry.current.details().contains("Pip"))
        assertEquals(4, contexts.size)
        assertEquals(listOf("lily", "george"), requests.map { it["voice"].asString })
        assertEquals(failed, library().archive(1).inferences())
        assertArrayEquals(jpeg, library().archive(0).page(0))
    }

    @Test fun anotherFailedJournalAndFocusLossPreservePreparedResetAcrossRestart() {
        library().current.next()
        rejectOpening()
        rejectOpening()
        assertEquals(5, contexts.size)
        assertTrue(library().archive(2).status().contains("spendMicros=40"))
        openings.add("trumpet")
        var foreground = true
        assertFalse(library().reset({ "fake" }, { foreground }) { if (it == "publish") foreground = false })
        assertEquals(0, library().current.storyId)
        assertArrayEquals(jpeg, library().archive(3).page(0))
        assertTrue(library().reset({ error("already purchased") }, { true }))
        assertEquals(3, library().current.storyId)
        assertEquals(6, contexts.size)
        assertEquals(listOf("lily", "george"), requests.map { it["voice"].asString })
    }

    @Test fun ambiguousOrDamagedRejectionsNeverAuthorizeFreshPurchases() {
        library().current.next()
        rejectOpening()
        val folder = temp.root.resolve(storyFolder(1))
        val retry = folder.resolve("0-bill-retry")
        val original = retry.readText()
        fun blocked() {
            assertThrows(Exception::class.java) { library().reset({ "fake" }, { true }) }
            assertEquals(0, library().current.storyId)
            assertFalse(temp.root.resolve(storyFolder(2)).exists())
            assertEquals(3, contexts.size)
            assertEquals(1, requests.size)
        }
        for (invalid in listOf("pending", "unknown", "", "done 55")) {
            retry.writeText(invalid)
            blocked()
        }
        retry.writeText(original)
        folder.resolve("0-bill-draw").writeText("pending")
        blocked()
        assertTrue(folder.resolve("0-bill-draw").delete())
        folder.resolve("0-inference-retry.json").writeText("{}")
        blocked()
    }

    @Test fun speechCanFinishAfterThePictureAndOnlyTheLatestListenerGetsIt() {
        val queue = mutableListOf<Runnable>()
        val book = open(network = Executor { queue.add(it) })
        book.next()
        assertArrayEquals(jpeg, book.page(0))
        assertEquals(0, requests.size)
        assertEquals(1, queue.size)
        book.narration(0) { fail("stale playback") }
        var published: File? = null
        open().narration(0) { published = it }
        assertNull(published)
        queue.single().run()
        assertArrayEquals(audio, published!!.readBytes())
        assertEquals(1, requests.size)
        published!!.writeBytes(audio.reversedArray())
        assertNull(open().read(0))
        assertEquals(1, requests.size)
    }

    @Test fun oldPicturesStaySilentAndTheNextTurnKeepsItsBranch() {
        MapleBook(temp.root, { it }, draw, writer).next()
        val book = open()
        assertNull(book.read(0))
        assertTrue(requests.isEmpty() && choices.isEmpty())
        for (item in listOf("acorn","berry","hat","star","sock","feather","puddle")) {
            word = item
            book.next()
        }
        val last = contexts.last()
        assertEquals(8, last["page"].asInt)
        assertEquals(5, last["recent"].asJsonArray.size())
        assertEquals("Maple found a feather.", last["memory"].asJsonObject["story_so_far"].asString)
        assertEquals(7, requests.size)
        assertEquals(1, choices.size)
        assertEquals(8, open().count)
    }

    @Test fun failedOrUnknownSpeechNeverBlocksPicturesOrTriggersReplay() {
        failSpeech = true
        val book = open()
        book.next()
        assertEquals(1, requests.size)
        assertNull(open().read(0))
        assertTrue(open().status().contains("speechUnresolved=1"))
        assertTrue(open().status().contains("pending=false"))
        failSpeech = false
        open().next()
        val next = open()
        assertNotNull(next.read(1))
        assertEquals(2, requests.size)
        assertTrue(next.inferences(1).any { it.contains("failed-transport") && !it.contains("Lost reply") })
        assertEquals(1, choices.size)
    }

    @Test fun aFullSpeechQueueLeavesAReadablePageWithNoSpeechCharge() {
        val busy = open(network = Executor { throw java.util.concurrent.RejectedExecutionException() })
        busy.next()
        assertArrayEquals(jpeg, busy.page(0))
        assertNull(open().read(0))
        assertTrue(open().status().contains("speechEstimateMicros=0 speechUnresolved=0 speechSkipped=1"))
        assertTrue(requests.isEmpty())
        open().next()
        assertEquals(1, requests.size)
        assertEquals(1, choices.size)
    }

    @Test fun uncommittedSpeechCannotPlayAndInterruptedImageIsNeverBoughtAgain() {
        val book = open()
        failImage = true
        assertThrows(IllegalStateException::class.java) { book.next() }
        assertNull(book.read(0))
        assertThrows(IllegalStateException::class.java) { open().next() }
        assertEquals(1, requests.size)
        assertNull(open().read(0))
    }
}
