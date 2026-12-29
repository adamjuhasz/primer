package org.primer.illustrations

import com.google.gson.JsonObject
import com.google.gson.JsonPrimitive
import java.io.File
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.ExecutionException
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit.SECONDS
import java.util.concurrent.atomic.AtomicBoolean
import java.util.zip.ZipFile
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class WindowTest {
    @get:Rule val temp = TemporaryFolder()
    private val key = { "fake" }
    private val active = AtomicBoolean(true)
    private val direct = Executor { it.run() }
    private val scenes = "drum boat hat bell cup shell sail sock shoe kite pear plum ring leaf tent rose bag train cart star acorn spoon pot chair stick".split(" ")
        .map { "Maple makes a little $it" }
    private val pictures by lazy {
        val source = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer").map(::File).first { it.isFile }
        ZipFile(source).use { zip ->
            List(6) { zip.getInputStream(zip.getEntry("pages/page-00${it + 1}.jpg")).use { stream -> stream.readBytes() } }
        }
    }
    private fun jpeg(i: Int) = pictures[i % pictures.size]
    private fun encoded(i: Int) = Base64.getEncoder().encodeToString(jpeg(i))
    private val contexts = CopyOnWriteArrayList<JsonObject>()
    private val references = ConcurrentHashMap<Int, String>()
    private val scripts = CopyOnWriteArrayList<String>()
    private var writing: (Int) -> Unit = {}
    private var drawing: (Int) -> Unit = {}

    private val writer = NextScene { path, body, _ ->
        assertEquals("/chat/completions", path)
        val messages = requireNotNull(body).json()["messages"].asJsonArray
        val i = contexts.size
        contexts.add(messages[1].asJsonObject["content"].asString.toByteArray().json())
        writing(i)
        val text = """{"illustration":"${scenes[i]}",
            "lines":[{"cue":"natural","text":"${scenes[i]}."},{"cue":"warmly","text":"Look!"}],
            "memory":{"story_so_far":"${scenes[i]}.","remember":"","in_play":""}}"""
        """{"model":"$WRITER_MODEL","choices":[{"finish_reason":"stop","message":{"content":${JsonPrimitive(text)}}}],
            "usage":{"cost":0.00002}}""".toByteArray()
    }

    private val draw = Router { path, body, _ ->
        assertEquals("/images", path)
        val data = requireNotNull(body).json()
        val prompt = data["prompt"].asString
        val i = scenes.indices.single { prompt.contains("${scenes[it]}.") }
        val reference = data["input_references"]?.asJsonArray?.single()?.asJsonObject
            ?.get("image_url")?.asJsonObject?.get("url")?.asString ?: ""
        check(references.putIfAbsent(i, reference) == null) { "Duplicate drawing" }
        drawing(i)
        """{"data":[{"b64_json":"${encoded(i)}"}],"usage":{"cost":0.008}}""".toByteArray()
    }

    private val speaker = SpeechRouter { path, body, _ ->
        assertEquals("/audio/speech", path)
        scripts.add(requireNotNull(body).json()["input"].asString)
        val frame = ByteArray(417).apply { this[0] = -1; this[1] = -5; this[2] = -112 }
        frame + frame
    }

    private fun open(overlap: Boolean = false): MapleBook {
        val speech = StorySpeech(temp.root.resolve(storyFolder(0)), 0, speaker, direct, direct) { it.first() }
        return MapleBook(temp.root, { it }, draw, writer, 0, speech, overlapOpening = overlap)
    }
    private fun seed() = open().apply { advance(0, key, active::get, {}) }
    private fun MapleBook.fill(from: Int) = prepareWindow(from, key, active::get, {})
    private fun MapleBook.tap(from: Int) = turnFrom(from, key, active::get, {})
    private fun assertPurchases(count: Int) {
        assertEquals(count, contexts.size)
        assertEquals(count, scripts.size)
        assertEquals(count, references.size)
    }
    private fun assertHistory(plan: Int, number: Int, vararg ancestors: Int) {
        val data = contexts[plan]
        assertEquals(number, data["page"].asInt)
        assertEquals(ancestors.map { scenes[it] }, data["recent"].asJsonArray.map { it.asJsonObject["illustration"].asString })
        assertEquals("${scenes[ancestors.last()]}.", data["memory"].asJsonObject["story_so_far"].asString)
    }
    private fun assertReference(plan: Int, anchor: Int) =
        assertEquals("data:image/jpeg;base64,${encoded(anchor)}", references[plan])

    @Test fun firstWriterOverlapsOpeningButNoOtherMediaRunsBeforePageIsVisible() {
        val writerBlocked = CountDownLatch(1)
        val release = CountDownLatch(1)
        writing = { if (it == 1) { writerBlocked.countDown(); check(release.await(8, SECONDS)) } }
        drawing = { i -> if (i == 0) check(writerBlocked.await(3, SECONDS)) }
        val book = open(overlap = true)
        try {
            book.advance(0, key, active::get, {})
            assertTrue(book.isVisible(0))
            assertFalse(book.isVisible(1))
            assertEquals(2, contexts.size)
            assertEquals(1, scripts.size)
            assertEquals(setOf(0), references.keys)
            assertTrue(book.status().contains("pending=true"))
            assertArrayEquals(jpeg(0), book.page(0))
        } finally { release.countDown() }
        book.fill(0)
        assertPurchases(11)
        assertHistory(1, 2, 0)
        assertReference(1, 0)
        assertTrue(book.status().endsWith("readyFrom=1 buffered=10"))
        assertEquals(1, open().tap(0))
    }

    @Test fun supersededOpeningWriterCanStillSettleItsActualCost() {
        val book = open(overlap = true)
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        writing = { if (it == 1) { entered.countDown(); check(release.await(8, SECONDS)) } }
        try {
            book.advance(0, key, active::get, {})
            assertTrue(entered.await(3, SECONDS))
            book.supersedeWindow()
            val directed = book.voiceTurnFrom(0, "more bears", key, active::get, {})
            assertEquals(2, directed)
            book.seen(directed)
            assertTrue(book.status().contains("spendMicros=16040 unknownPrices=1"))
        } finally { release.countDown() }
        val end = System.nanoTime() + SECONDS.toNanos(3)
        while (book.status().contains("unknownPrices=1") && System.nanoTime() < end) Thread.sleep(5)
        assertTrue(book.status().contains("spendMicros=16060 unknownPrices=0"))
        assertEquals(open().status(), book.status())
    }

    @Test fun occupiedDraftSlotCannotPoisonOrOverwriteTheOpening() {
        val book = open(overlap = true)
        val earlier = temp.root.resolve(book.folder).resolve("1-scene")
        earlier.writeText("reserved")
        book.advance(0, key, active::get, {})
        assertTrue(book.isVisible(0))
        assertEquals("reserved", earlier.readText())
        assertArrayEquals(jpeg(0), book.page(0))
        assertPurchases(1)
        assertFalse(open().status().contains("pending=true"))
    }

    @Test fun earlyFailureNeverPoisonsOpeningOrTriggersABlindRetry() {
        writing = { if (it == 1) error("unsettled writer") }
        val book = open(overlap = true)
        book.advance(0, key, active::get, {})
        assertThrows(ExecutionException::class.java) { book.fill(0) }
        assertEquals(2, contexts.size)
        assertEquals(1, scripts.size)
        for (reader in listOf(book, open())) {
            assertTrue(reader.openingOnly())
            assertArrayEquals(jpeg(0), reader.page(0))
            assertTrue(reader.status().contains("pages=1 pending=false spendMicros=8020 unknownPrices=1"))
        }
        assertEquals(2, book.tap(0))
        assertHistory(2, 2, 0)
    }

    @Test fun tenStayHiddenAcrossRestartAndOnlyFiveRemainingTriggersAnotherFive() {
        val first = seed()
        first.fill(0)
        assertPurchases(11)
        assertHistory(1, 2, 0)
        assertHistory(10, 11, 5, 6, 7, 8, 9)
        assertEquals(1, first.visibleLimit)
        assertEquals("1=${scenes[0]}", first.details())
        assertTrue(first.status().contains("pending=false spendMicros=88220 unknownPrices=0"))
        assertTrue(first.status().endsWith("readyFrom=1 buffered=10"))
        for (slot in 1..10) {
            assertFalse(first.isVisible(slot))
            assertNull(first.neighbor(slot, false))
            assertThrows(IllegalArgumentException::class.java) { first.page(slot) }
            var answered = false
            first.narration(slot) { assertNull(it); answered = true }
            assertTrue(answered)
        }
        assertNull(first.awaitCached(0) { false })
        assertNull(first.turnTarget(0))
        assertEquals(1, first.awaitCached(0) { true })
        assertArrayEquals(jpeg(1), first.page(1))
        assertNull(first.neighbor(0, true))
        val book = open()
        assertEquals(first.count, book.count)
        assertFalse(book.isVisible(1))
        assertNull(book.neighbor(0, true))
        for (slot in 1..5) {
            book.fill(slot - 1)
            assertPurchases(11)
            assertEquals(slot, book.tap(slot - 1))
            assertEquals(slot, book.turnTarget(slot - 1))
            assertNull(book.neighbor(slot - 1, true))
            book.seen(slot)
            assertEquals(slot, book.neighbor(slot - 1, true))
        }
        val restored = open()
        assertEquals(6, restored.visibleLimit)
        assertNull(restored.neighbor(5, true))
        restored.fill(5)
        assertPurchases(16)
        assertReference(11, 10)
        assertHistory(11, 12, 6, 7, 8, 9, 10)
        assertTrue(open().status().endsWith("readyFrom=6 buffered=10"))
    }

    @Test fun threeOverlappingDrawsShareTheLastReadyAnchorAndFirstTurnDoesNotWaitForRemainder() {
        val book = seed()
        val entered = CountDownLatch(3)
        val first = CountDownLatch(1)
        val rest = CountDownLatch(1)
        drawing = { i ->
            entered.countDown()
            check((if (i == 1) first else rest).await(15, SECONDS))
        }
        val pool = Executors.newFixedThreadPool(2)
        try {
            val refill = pool.submit { book.fill(0) }
            assertTrue(entered.await(5, SECONDS))
            assertPurchases(4)
            for (i in 1..3) assertReference(i, 0)
            assertTrue(book.status().contains("pending=true"))
            book.fill(0) // coalesce
            val checking = CountDownLatch(1)
            val tap = pool.submit<Int?> { book.awaitCached(0) { checking.countDown(); true } }
            assertTrue(checking.await(5, SECONDS))
            assertFalse(tap.isDone)
            first.countDown()
            assertEquals(1, tap.get(5, SECONDS))
            assertFalse(refill.isDone)
            assertArrayEquals(jpeg(1), book.page(1))
            book.seen(1)
            assertEquals(1, book.neighbor(0, true))
            assertNull(book.neighbor(1, true))
            rest.countDown()
            refill.get(10, SECONDS)
            assertPurchases(11)
            assertReference(4, 1)
            assertTrue(book.status().contains("pending=false spendMicros=88220 unknownPrices=0"))
            assertEquals(2, open().tap(1))
        } finally {
            first.countDown()
            rest.countDown()
            pool.shutdownNow()
            pool.awaitTermination(5, SECONDS)
        }
    }

    @Test fun cancelledReaderDoesNotOfferTheLateImageAndASecondReaderCanReuseIt() {
        val book = seed()
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        drawing = { i ->
            if (i == 1) {
                entered.countDown()
                check(release.await(10, SECONDS))
            }
        }
        val cancelled = CountDownLatch(1)
        val checking = CountDownLatch(1)
        val pool = Executors.newFixedThreadPool(2)
        try {
            val refill = pool.submit { book.fill(0) }
            assertTrue(entered.await(5, SECONDS))
            val tap = pool.submit<Int?> {
                book.awaitCached(0) {
                    checking.countDown()
                    !cancelled.await(5, SECONDS)
                }
            }
            assertTrue(checking.await(5, SECONDS))
            cancelled.countDown()
            release.countDown()
            assertNull(tap.get(5, SECONDS))
            refill.get(10, SECONDS)
            assertNull(book.turnTarget(0))
            assertFalse(book.isVisible(1))
            assertEquals(1, book.awaitCached(0) { true })
            assertPurchases(11)
        } finally {
            cancelled.countDown()
            release.countDown()
            pool.shutdownNow()
            pool.awaitTermination(5, SECONDS)
        }
    }

    @Test fun cachedOfferRechecksCancellationAndVisitAfterVerification() {
        val book = seed()
        book.fill(0)
        for (cancel in listOf(true, false)) {
            val cancelled = java.util.concurrent.CompletableFuture<Unit>()
            var checks = 0
            val offered = book.awaitCached(0, cancelled) {
                // The first check admits the turn. At the final check the visit
                // has changed, or cancellation races the callback itself.
                if (++checks == 1) true else {
                    if (cancel) cancelled.complete(Unit)
                    cancel
                }
            }
            assertNull(offered)
            assertFalse(book.isVisible(1))
            assertNull(book.turnTarget(0))
            assertEquals(1, book.visibleLimit)
        }
        assertEquals(1, book.awaitCached(0) { true })
        assertPurchases(11)
    }

    @Test fun wheelThenTapCanReplaceAStalledForegroundPostWithoutBillReuse() {
        val book = seed()
        book.seen(book.tap(0))
        val gate = TurnRequests()
        val cancelled = java.util.concurrent.CompletableFuture<Unit>()
        val old = requireNotNull(gate.claim(1, false, cancelled))
        val entered = CountDownLatch(1)
        val disconnected = CountDownLatch(1)
        drawing = { if (it == 2) {
            val detach = RefillCalls.register { disconnected.countDown() }
            entered.countDown()
            try {
                check(disconnected.await(4, SECONDS))
                throw java.io.IOException("Lost response")
            } finally { detach() }
        } }
        val serial = Executors.newSingleThreadExecutor()
        try {
            val stalled = serial.submit<Int> { old.fetch { book.tap(1) } }
            assertTrue(entered.await(2, SECONDS))
            assertTrue(gate.busy())
            assertNull(gate.claim(1, false, java.util.concurrent.CompletableFuture()))
            cancelled.complete(Unit)
            assertFalse(gate.busy())
            val next = requireNotNull(gate.claim(0, false, java.util.concurrent.CompletableFuture()))
            assertTrue(disconnected.await(2, SECONDS))
            assertThrows(ExecutionException::class.java) { stalled.get(2, SECONDS) }
            assertFalse(gate.finish(old))
            assertTrue(gate.busy())
            val slot = serial.submit<Int> { next.fetch { book.tap(0) } }.get(2, SECONDS)
            assertTrue(gate.finish(next))
            assertEquals(3, slot)
            book.seen(slot)
            assertEquals(3, open().neighbor(0, true))
            assertTrue(open().status().contains("unknownPrices=1"))
            assertEquals(setOf(0, 1, 2, 3), references.keys)
        } finally { disconnected.countDown(); serial.shutdownNow() }
    }

    @Test fun returningToSameParentLeavesOutstandingChargeAlone() {
        val gate = TurnRequests()
        val cancelled = java.util.concurrent.CompletableFuture<Unit>()
        val old = requireNotNull(gate.claim(2, false, cancelled))
        cancelled.complete(Unit)
        val next = requireNotNull(gate.claim(2, false, java.util.concurrent.CompletableFuture()))
        assertFalse(old.calls.cancelled)
        assertFalse(gate.finish(old))
        gate.reset()
        assertTrue(next.calls.cancelled)
        assertFalse(gate.finish(next))
        assertFalse(gate.busy())
    }

    @Test fun voiceCanSupersedeStalledRefillWithoutReusingItsChargeOrCancellingTheNewBranch() {
        val book = seed()
        val entered = CountDownLatch(1)
        val closed = CountDownLatch(1)
        writing = { i ->
            if (i == 1) {
                val detach = RefillCalls.register { closed.countDown() }
                entered.countDown()
                try {
                    check(closed.await(5, SECONDS))
                    throw java.io.IOException("Canceled speculative POST")
                } finally { detach() }
            }
        }
        val serial = Executors.newSingleThreadExecutor()
        try {
            val fill = serial.submit { book.fill(0) }
            assertTrue(entered.await(3, SECONDS))
            book.supersedeWindow()
            val directed = serial.submit<Int> { book.voiceTurnFrom(0, "more bears", key, active::get, {}) }
            assertTrue(closed.await(2, SECONDS))
            assertThrows(ExecutionException::class.java) { fill.get(2, SECONDS) }
            assertEquals(2, directed.get(3, SECONDS))
            book.seen(2)
            assertEquals(2, open().neighbor(0, true))
            assertEquals(3, contexts.size)
            assertEquals(setOf(0, 2), references.keys)
            assertTrue(open().status().contains("unknownPrices=1"))
        } finally {
            closed.countDown()
            serial.shutdownNow()
            serial.awaitTermination(5, SECONDS)
        }
    }

    @Test fun interruptionWakesTapBeforeBlockedDrawCanComplete() {
        val book = seed()
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        drawing = { entered.countDown(); check(release.await(10, SECONDS)) }
        val cancel = java.util.concurrent.CompletableFuture<Unit>()
        val waiting = CountDownLatch(1)
        val pool = Executors.newFixedThreadPool(2)
        try {
            val fill = pool.submit { book.fill(0) }
            assertTrue(entered.await(5, SECONDS))
            val tap = pool.submit<Int?> { book.awaitCached(0, cancel) { waiting.countDown(); true } }
            assertTrue(waiting.await(5, SECONDS))
            assertThrows(java.util.concurrent.TimeoutException::class.java) {
                tap.get(100, java.util.concurrent.TimeUnit.MILLISECONDS)
            }
            cancel.complete(Unit)
            assertNull(tap.get(1, SECONDS))
            assertFalse(fill.isDone)
            release.countDown()
            fill.get(10, SECONDS)
            assertFalse(book.isVisible(1))
            assertEquals(1, book.awaitCached(0) { true })
            assertPurchases(11)
        } finally {
            release.countDown()
            pool.shutdownNow()
            pool.awaitTermination(5, SECONDS)
        }
    }

    @Test fun changedDraftBytesCannotBeOfferedOrReplacedByAnotherPurchase() {
        val book = seed()
        book.fill(0)
        temp.root.resolve(storyFolder(0)).resolve("1-page").writeBytes(jpeg(2))
        for (reader in listOf(book, open())) {
            assertThrows(IllegalArgumentException::class.java) { reader.awaitCached(0) { true } }
            assertThrows(IllegalArgumentException::class.java) { reader.tap(0) }
            assertFalse(reader.isVisible(1))
            assertNull(reader.turnTarget(0))
            assertArrayEquals(jpeg(0), reader.page(0))
        }
        assertPurchases(11)
    }

    @Test fun cancellationAfterTheWriterSettlesLeavesAChargedHoleAndNoVoiceOrDrawing() {
        val book = seed()
        writing = { if (it == 1) active.set(false) }
        book.fill(0)
        assertEquals(2, contexts.size)
        assertEquals(1, scripts.size)
        assertEquals(1, references.size)
        val restored = open()
        assertTrue(restored.status().contains("pages=1 pending=false spendMicros=8040 unknownPrices=0"))
        assertNull(restored.awaitCached(0) { true })
        active.set(true)
        assertEquals(2, restored.tap(0))
        assertHistory(2, 2, 0)
        assertReference(2, 0)
        restored.seen(2)
        assertEquals(2, open().neighbor(0, true))
        assertTrue(open().status().contains("pending=false spendMicros=16060 unknownPrices=0"))
    }

    @Test fun failedFirstImageOrphansPaidDescendantsWithoutRebuyingOrExposingThem() {
        val book = seed()
        val entered = CountDownLatch(3)
        drawing = { i ->
            entered.countDown()
            check(entered.await(5, SECONDS))
            if (i == 1) error("Lost response")
        }
        assertThrows(ExecutionException::class.java) { book.fill(0) }
        assertPurchases(4)
        assertEquals(4, book.count)
        val restored = open()
        for (reader in listOf(book, restored)) {
            assertTrue(reader.status().contains("pages=1 pending=false spendMicros=24080 unknownPrices=1"))
            assertNull(reader.neighbor(0, true))
            assertNull(reader.awaitCached(0) { true })
            assertEquals(1, reader.visibleLimit)
            for (i in 1..3) assertFalse(reader.isVisible(i))
        }
        assertEquals(4, restored.tap(0))
        assertHistory(4, 2, 0)
        assertReference(4, 0)
        restored.seen(4)
        assertEquals(4, open().neighbor(0, true))
        assertPurchases(5)
    }

    @Test fun earlierAndVoiceBranchesUseOnlyTheirOwnHistoryAndPreservePublishedWheelUntilSeen() {
        val book = seed()
        book.fill(0)
        book.seen(book.tap(0))
        book.seen(book.tap(1))
        assertNull(book.awaitCached(0) { true })
        assertEquals(11, book.tap(0))
        assertHistory(11, 2, 0)
        assertReference(11, 0)
        assertEquals(1, book.neighbor(0, true))
        assertEquals(11, book.turnTarget(0))
        assertEquals(0, open().restorePosition(11))
        assertEquals(2, open().restorePosition(10))
        assertEquals(0, open().restorePosition(Int.MAX_VALUE))
        book.seen(11)
        assertEquals(11, open().restorePosition(11))
        assertEquals(11, book.neighbor(0, true))
        assertArrayEquals(jpeg(2), book.page(2))
        assertNull(book.awaitCached(2) { true })
        book.fill(11)
        assertHistory(12, 3, 0, 11)
        assertReference(12, 11)
        assertFalse(book.onContinuation(2, 12))
        assertTrue(book.onContinuation(11, 21))
        assertEquals(22, book.voiceTurnFrom(11, "blue dinosaur riding a rocket", key, active::get, {}))
        assertHistory(22, 3, 0, 11)
        assertReference(22, 11)
        book.seen(22)
        val reopened = open()
        assertEquals(22, reopened.neighbor(11, true))
        assertFalse(reopened.isVisible(12))
        assertEquals(11, reopened.neighbor(22, false))
        assertPurchases(23)
    }
}
