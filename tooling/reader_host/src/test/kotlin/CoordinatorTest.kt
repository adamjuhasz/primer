package org.primer.book

import com.google.gson.JsonPrimitive
import java.util.Base64
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executor
import java.util.zip.ZipFile
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.primer.illustrations.*
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/** Real coordinator, archive and journals. Fake transports and three manually pumped queues. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = Config.NONE)
class CoordinatorTest {
    @get:Rule val temp = TemporaryFolder()
    private class Lane : Executor {
        val jobs = ArrayDeque<Runnable>()
        override fun execute(command: Runnable) { jobs.addLast(command) }
        fun runOne() = jobs.removeFirst().run()
    }

    private val main = Lane()
    private val cache = Lane()
    private val writer = Lane()
    private var current = true
    private val visit = GenerationVisit(88) { current }
    private val log = ReaderDiagnostics { 0 }
    private var plans = 0
    private var draws = 0
    private val page by lazy {
        ZipFile(checkNotNull(System.getProperty("reader.book"))).use { z ->
            z.getInputStream(z.getEntry("pages/page-001.jpg")).use { it.readBytes() }
        }
    }
    private val objects = "drum boat hat bell cup shell sail sock shoe kite pear plum ring leaf tent rose".split(' ')
    private val library by lazy {
        StoryLibrary(temp.root) { id ->
            val plan = NextScene { _, _, _ ->
                val start = 8 * plans++
                val content = (start until start + 8).joinToString(",", "{\"pages\":[", "]}") {
                    val scene = "Maple finds a little ${objects[it]}"
                    """{"illustration":"$scene","lines":[{"cue":"natural","text":"Here comes a ${objects[it]}!"}],
                    "memory":{"story_so_far":"$scene.","remember":"","in_play":""}}"""
                }
                """{"model":"$BATCH_WRITER_MODEL","choices":[{"finish_reason":"stop",
                    "message":{"content":${JsonPrimitive(content)}}}],"usage":{"cost":0.00002}}""".toByteArray()
            }
            val draw = Router { _, _, _ ->
                draws++
                """{"data":[{"b64_json":"${Base64.getEncoder().encodeToString(page)}"}],"usage":{"cost":0.008}}""".toByteArray()
            }
            MapleBook(temp.root, { it }, draw, plan, id, layout = SheetLayout.DEFAULT,
                split = { bytes, grid -> List(grid.cells) { bytes } })
        }
    }
    private val turns = GenerationCoordinator({ library }, { true }, { "fake" }, { true }, main, log, writer, cache)
    private val results = mutableListOf<Boolean>()

    private fun seed() {
        assertTrue(turns.submit(visit, 0, -1) { results.add(it) })
        assertFalse(turns.submit(visit, 0, -1) { fail() })
        cache.runOne()
        assertEquals(0, plans)
        writer.runOne()
        main.runOne()
        assertEquals(turns.state, listOf(true), results)
        assertEquals(1, plans)
        assertEquals(1, draws)
        assertTrue(writer.jobs.isEmpty())
    }

    @Test fun onlyPresentationStartsOneRefillAndCacheHitDoesNotWaitOnWriter() {
        seed()
        val book = library.current
        turns.presented(visit, book, 0)
        cache.runOne()
        assertEquals(1, writer.jobs.size)
        assertTrue(turns.submit(visit, book.count, 0, automatic = true) { results.add(it) })
        cache.runOne()
        main.runOne()
        assertEquals(listOf(true, true), results)
        assertTrue(log.snapshot().any { it.endsWith(":CACHE_HIT") })
        assertEquals(1, draws)
        writer.runOne()
        assertEquals(turns.state, 2, plans)
        assertEquals(4, draws)
        assertEquals(16, book.count)
        assertFalse(book.isVisible(8))
        assertTrue(writer.jobs.isEmpty())
        assertTrue(cache.jobs.isEmpty())
    }

    @Test fun interruptedVisitCannotRefillAndAutomaticMissCannotBuy() {
        seed()
        val book = library.current
        turns.presented(visit, book, 0)
        cache.runOne()
        turns.interrupt()
        writer.runOne()
        assertTrue(turns.submit(visit, book.count, 3, automatic = true) { results.add(it) })
        cache.runOne()
        main.runOne()
        assertEquals(listOf(true, false), results)
        assertEquals("paused-cache", turns.state)
        assertTrue(writer.jobs.isEmpty())
        assertEquals(1, draws)
        assertEquals(1, plans)
    }

    @Test fun canceledAndSupersededVisitsCannotReceiveOrPurchase() {
        seed()
        val stop = CompletableFuture<Unit>()
        assertTrue(turns.submit(visit, 4, 0, cancelled = stop) { fail("late delivery") })
        cache.runOne()
        stop.complete(Unit)
        assertTrue(turns.submit(visit, 4, 0, idea = "test idea") { results.add(it) })
        main.runOne()
        assertTrue(turns.busy)
        cache.runOne()
        current = false
        writer.runOne()
        main.runOne()
        assertEquals(listOf(true, false), results)
        assertFalse(turns.busy)
        assertEquals(1, plans)
        assertEquals(1, draws)
        assertFalse(log.snapshot().toString().contains("idea"))
    }

    @Test fun interruptedResetCannotPublishOrCallProvider() {
        seed()
        val original = library.current
        turns.reset(visit, {}) { results.add(it) }
        assertTrue(turns.inReset)
        turns.reset(visit, { fail() }) { fail() }
        assertFalse(turns.submit(visit, 4, 0) { fail() })
        current = false
        writer.runOne()
        main.runOne()
        assertFalse(turns.inReset)
        assertEquals(listOf(true, false), results)
        assertSame(original, library.current)
        assertEquals(1, plans)
    }
}
