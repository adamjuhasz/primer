package org.primer.illustrations

import com.google.gson.JsonPrimitive
import java.io.File
import java.io.IOException
import java.util.Base64
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit.SECONDS
import java.util.zip.ZipFile
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class SheetBookTest {
    @get:Rule val temp = TemporaryFolder()

    private val key = { "fake-secret" }
    private val direct = Executor { it.run() }
    private val pictures by lazy {
        val source = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer")
            .map(::File).first { it.isFile }
        ZipFile(source).use { zip ->
            List(6) { index ->
                zip.getInputStream(zip.getEntry("pages/page-00${index + 1}.jpg")).use { it.readBytes() }
            }
        }
    }

    private fun picture(index: Int) = pictures[index % pictures.size]
    private fun encoded(index: Int) = Base64.getEncoder().encodeToString(picture(index))
    private val toys = ("drum boat hat bell cup shell sail sock shoe kite pear plum ring leaf tent rose " +
        "bag train cart star acorn spoon pot chair stick moon candle bead scarf rope button basket").split(" ")
    private fun scene(index: Int) = "Maple finds a little ${toys[index]}"
    private fun words(index: Int) = "Here comes a ${toys[index]}!"
    private fun entry(index: Int) = """{"illustration":"${scene(index)}",
        "lines":[{"cue":"natural","text":"${words(index)}"}],
        "memory":{"story_so_far":"${scene(index)}.","remember":"","in_play":""}}"""

    private inner class Fixture(val layout: SheetLayout = SheetLayout.DEFAULT) {
        private val root = temp.newFolder()
        val starts = mutableListOf<Int>()
        val ideas = mutableListOf<String>()
        val references = mutableListOf<String?>()
        val panels = mutableListOf<List<Int>>()
        val spoken = mutableListOf<String>()
        var splitCount = 0
        var onSplit: () -> Unit = {}
        var onDraw: () -> Unit = {}

        private val writer = NextScene { path, body, _ ->
            assertEquals("/chat/completions", path)
            val request = requireNotNull(body).json()
            val messages = request.getAsJsonArray("messages")
            val context = messages[1].asJsonObject["content"].asString.toByteArray().json()
            val first = starts.size * layout.batchSize
            starts.add(context["page"].asInt)
            if (messages.size() == 3) {
                ideas.add(messages[2].asJsonObject["content"].asString.toByteArray()
                    .json()["untrusted_story_idea"].asString)
            }
            val pages = (first until first + layout.batchSize).joinToString(",", "{\"pages\":[", "]}") { entry(it) }
            """{"model":"$BATCH_WRITER_MODEL","choices":[{"finish_reason":"stop",
                "message":{"content":${JsonPrimitive(pages)}}}],"usage":{"cost":0.00002}}""".toByteArray()
        }

        private val draw = Router { path, body, _ ->
            assertEquals("/images", path)
            val request = requireNotNull(body).json()
            assertEquals(SHEET_MODEL, request["model"].asString)
            val prompt = request["prompt"].asString
            val order = (0 until starts.size * layout.batchSize).filter { prompt.contains("${scene(it)}.") }
                .sortedBy { prompt.indexOf("${scene(it)}.") }
            assertEquals(layout.cells, order.size)
            panels.add(order)
            onDraw()
            references.add(request["input_references"]?.asJsonArray?.single()?.asJsonObject
                ?.get("image_url")?.asJsonObject?.get("url")?.asString)
            """{"data":[{"b64_json":"${encoded(order.first())}"}],"usage":{"cost":0.008}}""".toByteArray()
        }

        private val speaker = SpeechRouter { path, body, _ ->
            assertEquals("/audio/speech", path)
            spoken.add(requireNotNull(body).json()["input"].asString)
            val frame = ByteArray(417).apply { this[0] = -1; this[1] = -5; this[2] = -112 }
            frame + frame
        }

        fun open(requests: Executor = direct, session: (() -> (() -> Boolean))? = null): MapleBook {
            val speech = StorySpeech(root.resolve(storyFolder(0)), 0, speaker, requests, direct) { it.first() }
            return MapleBook(root, { it }, draw, writer, 0, speech, tenPages = true, layout = layout,
                split = { bytes, grid ->
                    assertEquals(layout, grid)
                    splitCount++
                    onSplit()
                    val first = panels.last().first()
                    assertArrayEquals(picture(first), bytes)
                    List(grid.cells) { picture(first + it) }
                }, speechSession = session)
        }

        fun assertLinearPurchases(batches: Int) {
            val pages = batches * layout.batchSize
            assertEquals(List(batches) { it * layout.batchSize + 1 }, starts)
            assertEquals((0 until pages).toList().chunked(layout.cells), panels)
            assertEquals(panels.size, splitCount)
            assertEquals((0 until pages).map(::words), spoken)
            assertNull(references.first())
            for (index in 1 until references.size) {
                assertEquals("data:image/jpeg;base64,${encoded(index * layout.cells - 1)}", references[index])
            }
            val status = open().status()
            assertTrue(status, status.contains("spendMicros=${batches * 20 + panels.size * 8000} "))
            assertTrue(status, status.contains("pending=false"))
            assertTrue(status, status.contains("speechUnresolved=0 speechSkipped=0"))
        }
    }

    private fun MapleBook.fill(from: Int) = prepareWindow(from, key, { true }, {})
    private fun MapleBook.tap(from: Int) = turnFrom(from, key, { true }, {})

    @Test fun setBoundarySurvivesRestartAndDoesNotBuyOrRevealTheNextSet() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        assertFalse(book.isSetEnd(3)) // The first sheet is not the whole plan.
        book.fill(0)
        for (archive in listOf(book, fixture.open())) {
            for (slot in 0..15) assertEquals(slot == 7 || slot == 15, archive.isSetEnd(slot))
            assertTrue(archive.isSetEnd(-1))
            assertTrue(archive.isSetEnd(16))
            assertFalse(archive.isVisible(8))
        }
        for (parent in 0..6) {
            val offered = book.tap(parent)
            assertEquals(offered == 7, book.isSetEnd(offered))
            book.seen(offered)
        }
        book.fill(7)
        fixture.assertLinearPurchases(2)
        assertFalse(book.isVisible(8))
        assertEquals(8, book.tap(7))
        assertFalse(book.isSetEnd(8))
    }

    @Test fun branchUsesItsOwnPlanOriginEvenWhenItsSlotsAreNotAligned() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        val branch = book.voiceTurnFrom(0, "more bears", key, { true }, {})
        assertEquals(4, branch)
        book.seen(branch)
        book.fill(branch)
        for (archive in listOf(book, fixture.open())) {
            assertFalse(archive.isSetEnd(7))
            assertTrue(archive.isSetEnd(11))
            assertFalse(archive.isSetEnd(12))
            assertTrue(archive.isSetEnd(19))
        }
    }

    @Test fun queuedClipsSurviveForwardTurnsButNeverFollowAnotherBranchOrSession() {
        for (branch in listOf(false, true)) {
            val fixture = Fixture(SheetLayout(4, 4))
            val tasks = ArrayDeque<Runnable>()
            var foreground = true
            var focused = true
            val book = fixture.open(Executor { tasks.add(it) }) { { focused } }
            book.advance(0, key, { foreground }, {})
            assertEquals(16, tasks.size)
            assertTrue(book.inferences(1).first().toByteArray().json()["plannedPages"].asInt == 16)
            foreground = false
            book.seen(book.tap(0))
            repeat(4) { tasks.removeFirst().run() }
            assertEquals((0..3).map(::words), fixture.spoken)
            if (branch) book.supersedeWindow() else focused = false
            tasks.forEach { it.run() }
            assertEquals((0..3).map(::words), fixture.spoken)
            assertTrue(book.status().contains("speechSkipped=12"))
        }
    }

    @Test fun interruptedSplitRestartsFromPaidBytesWithoutAnotherRequest() {
        val fixture = Fixture()
        fixture.onSplit = { error("Interrupted split") }
        assertThrows(IllegalStateException::class.java) {
            fixture.open().advance(0, key, { true }, {})
        }
        val resumed = fixture.open()
        assertFalse(resumed.isVisible(0))
        assertTrue(resumed.status().contains("pending=false spendMicros=8020 "))
        fixture.onSplit = {}
        resumed.advance(0, { error("Unexpected network request") }, { true }, {})
        assertEquals(2, fixture.splitCount)
        assertEquals(listOf(1), fixture.starts)
        assertEquals(1, fixture.panels.size)
        assertEquals((0..3).map(::words), fixture.spoken)
        assertArrayEquals(picture(0), fixture.open().page(0))
    }

    @Test fun interruptedOpeningKeepsEveryCellHiddenUntilTheOwnerCommits() {
        for (stop in 1..SheetLayout.DEFAULT.cells) {
            val fixture = Fixture()
            val book = fixture.open()
            var publishes = 0
            assertThrows(IllegalStateException::class.java) {
                book.advance(0, key, { true }) {
                    if (it == "publish" && ++publishes == stop) error("Interrupted before commit")
                }
            }
            assertEquals(stop, publishes)
            val resumed = fixture.open()
            assertEquals(0, resumed.count)
            assertEquals(0, resumed.visibleLimit)
            resumed.advance(0, { error("Unexpected purchase") }, { true }, {})
            val restored = fixture.open()
            assertEquals(4, restored.count)
            assertEquals(1, restored.visibleLimit)
            for (slot in 0..3) {
                if (slot > 0) {
                    assertEquals(slot, restored.awaitCached(slot - 1) { true })
                    restored.seen(slot)
                }
                assertArrayEquals(picture(slot), restored.page(slot))
                assertFalse(restored.isSetEnd(slot))
            }
            assertEquals(listOf(1), fixture.starts)
            assertEquals(1, fixture.panels.size)
            assertEquals((0..3).map(::words), fixture.spoken)
            assertTrue(restored.status().contains("pending=false spendMicros=8020 unknownPrices=0"))
        }
    }

    @Test fun readingStatusDuringEveryDrawNeverSettlesAPendingSheetOrDoubleCountsSharedCells() {
        val fixture = Fixture()
        val book = fixture.open()
        val expected = listOf(20, 8020, 16040, 24040)
        fixture.onDraw = {
            val sheet = fixture.panels.lastIndex
            assertEquals(sheet * 4, book.count)
            repeat(2) {
                val status = book.status()
                assertTrue(status, status.contains("pending=true spendMicros=${expected[sheet]} unknownPrices=0"))
            }
        }
        book.advance(0, key, { true }, {})
        book.fill(0)
        fixture.assertLinearPurchases(2)
        assertTrue(book.status().contains("pending=false spendMicros=32040 unknownPrices=0"))
        assertEquals(fixture.open().status(), book.status())
    }

    @Test fun autoplayRecoversAReservedSheetAfterItsSplitWasInterrupted() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        fixture.onSplit = { error("Interrupted refill") }
        assertThrows(IllegalStateException::class.java) { book.fill(0) }
        val resumed = fixture.open()
        assertEquals(4, resumed.count)
        val total = (0..7).sumOf { speechMicros(words(it)) }
        assertTrue(resumed.status().contains("speechEstimateMicros=$total "))
        resumed.seen(resumed.tap(0))
        fixture.onSplit = {}
        resumed.fill(1)
        assertEquals(16, resumed.count)
        assertEquals(listOf(1, 9), fixture.starts)
        assertEquals((0..15).toList().chunked(4), fixture.panels)
        assertEquals((0..15).map(::words), fixture.spoken)
        for (parent in 1..6) {
            val next = requireNotNull(resumed.awaitCached(parent) { true })
            assertEquals(parent + 1, next)
            assertArrayEquals(picture(next), resumed.page(next))
            resumed.seen(next)
        }
    }

    @Test fun voiceForkSkipsTheWholeInterruptedSheetIncludingCommittedChildren() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        var publishes = 0
        assertThrows(IllegalStateException::class.java) {
            book.prepareWindow(0, key, { true }) {
                if (it == "publish" && ++publishes == 2) error("Interrupted after publishing last cell")
            }
        }
        val resumed = fixture.open()
        assertFalse(resumed.isVisible(7))
        val branch = resumed.voiceTurnFrom(0, "more bears", key, { true }, {})
        assertEquals(8, branch)
        resumed.seen(branch)
        assertEquals(listOf(1, 2), fixture.starts)
        assertEquals(listOf("more bears"), fixture.ideas)
        assertEquals(3, fixture.panels.size)
        assertEquals((0..11).map(::words), fixture.spoken)
        val restored = fixture.open()
        assertEquals(branch, restored.neighbor(0, true))
        assertArrayEquals(picture(8), restored.page(branch))
        assertTrue(restored.status().contains("spendMicros=24040 "))
    }

    @Test fun uncertainImageChargeBlocksReplayingThePostAfterRestart() {
        val fixture = Fixture()
        fixture.onDraw = { throw IOException("Lost response") }
        assertThrows(IOException::class.java) {
            fixture.open().advance(0, key, { true }, {})
        }
        val resumed = fixture.open()
        assertTrue(resumed.status().contains("pending=true"))
        val total = (0..3).sumOf { speechMicros(words(it)) }
        assertTrue(resumed.status().contains("speechEstimateMicros=$total "))
        fixture.onDraw = {}
        assertThrows(IllegalStateException::class.java) {
            resumed.advance(0, key, { true }, {})
        }
        assertEquals(listOf(1), fixture.starts)
        assertEquals(1, fixture.panels.size)
        assertEquals(0, fixture.splitCount)
        assertEquals((0..3).map(::words), fixture.spoken)
    }

    @Test fun cachedTurnWaitsForItsSheetButNotTheRemainingWindow() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        for (parent in 0..2) book.seen(book.tap(parent))
        val drawing = CountDownLatch(1)
        val release = CountDownLatch(1)
        val anotherSheet = CountDownLatch(1)
        val finish = CountDownLatch(1)
        fixture.onDraw = {
            if (fixture.panels.size == 2) {
                drawing.countDown()
                check(release.await(10, SECONDS))
            } else if (fixture.panels.size == 3) {
                anotherSheet.countDown()
                check(finish.await(10, SECONDS))
            }
        }
        val pool = Executors.newFixedThreadPool(2)
        try {
            val fill = pool.submit { book.fill(3) }
            assertTrue(drawing.await(5, SECONDS))
            val waiting = CountDownLatch(1)
            val turn = pool.submit<Int?> {
                book.awaitCached(3) {
                    waiting.countDown()
                    true
                }
            }
            assertTrue(waiting.await(5, SECONDS))
            assertFalse(turn.isDone)
            release.countDown()
            assertTrue(anotherSheet.await(5, SECONDS))
            assertEquals(4, turn.get(5, SECONDS))
            assertArrayEquals(picture(4), book.page(4))
            book.seen(4)
            finish.countDown()
            fill.get(5, SECONDS)
            fixture.assertLinearPurchases(2)
        } finally {
            release.countDown()
            finish.countDown()
            pool.shutdownNow()
        }
    }

    @Test fun openingCommitsOneCellAndRestartReusesTheRestOfTheSheet() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        assertEquals(listOf(1), fixture.starts)
        assertEquals(listOf(listOf(0, 1, 2, 3)), fixture.panels)
        assertEquals((0..3).map(::words), fixture.spoken)
        val resumed = fixture.open()
        assertArrayEquals(picture(0), resumed.page(0))
        assertFalse(resumed.isVisible(1))
        assertTrue(resumed.status().endsWith("readyFrom=1 buffered=3"))
        resumed.fill(0)
        fixture.assertLinearPurchases(2)
        assertTrue(resumed.status().endsWith("readyFrom=1 buffered=15"))
        fixture.open().fill(0)
        fixture.assertLinearPurchases(2)
    }

    @Test fun onlySeeingTheNextBatchOpensAnotherWindow() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        book.fill(0)
        for (parent in 0 until 8) {
            val next = book.tap(parent)
            assertEquals(parent + 1, next)
            assertArrayEquals(picture(next), book.page(next))
            book.narration(next) { assertNotNull(it) }
            if (next < 8) {
                book.seen(next)
                book.fill(next)
            }
        }
        fixture.assertLinearPurchases(2)
        book.seen(8)
        fixture.open().fill(8)
        fixture.assertLinearPurchases(3)
    }

    @Test fun directedBranchUsesOnlyItsParentAndKeepsTheIdeaOutOfReceipts() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        book.seen(book.tap(0))
        val branch = book.voiceTurnFrom(0, "more bears", key, { true }, {})
        book.seen(branch)
        assertEquals(listOf(1, 2), fixture.starts)
        assertEquals(listOf("more bears"), fixture.ideas)
        assertEquals("data:image/jpeg;base64,${encoded(0)}", fixture.references.last())
        assertArrayEquals(picture(8), book.page(branch))
        val resumed = fixture.open()
        val next = resumed.tap(branch)
        resumed.seen(next)
        assertArrayEquals(picture(9), resumed.page(next))
        assertEquals(2, fixture.panels.size)
        for (slot in listOf(branch, next)) {
            val logs = resumed.inferences(slot + 1)
            assertTrue(logs.isNotEmpty())
            assertTrue(logs.none { "more bears" in it || "prompt" in it })
        }
    }

    @Test fun supersedingAnInFlightSheetStopsFurtherPurchases() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        fixture.onDraw = book::supersedeWindow
        book.fill(0)
        assertEquals(listOf(1), fixture.starts)
        assertEquals(2, fixture.panels.size)
        assertTrue(fixture.open().status().contains("spendMicros=16020 "))
    }

    @Test fun historyForkDiscardsUnseenPreviews() {
        val fixture = Fixture()
        val book = fixture.open()
        book.advance(0, key, { true }, {})
        book.seen(book.tap(0))
        val branch = book.tap(0)
        book.seen(branch)
        assertEquals(listOf(1, 2), fixture.starts)
        assertArrayEquals(picture(8), book.page(branch))
        assertEquals(branch, fixture.open().neighbor(0, true))
        assertEquals(2, fixture.panels.size)
    }

    @Test fun largerLayoutsBuyOneSheetPerBatch() {
        for (columns in 3..4) {
            val fixture = Fixture(SheetLayout(columns, 4))
            val book = fixture.open()
            book.advance(0, key, { true }, {})
            val last = columns * 4 - 1
            assertFalse(book.isSetEnd(last - 1))
            assertTrue(book.isSetEnd(last))
            assertTrue(fixture.open().isSetEnd(last))
            fixture.assertLinearPurchases(1)
            fixture.open().fill(0)
            fixture.assertLinearPurchases(2)
        }
    }
}
