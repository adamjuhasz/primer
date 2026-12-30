package org.primer.illustrations

import java.io.File
import java.nio.file.Files
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/** One supervised run. Slot numbers are permanent, including after a crash or an app update. */
class MapleBook @JvmOverloads internal constructor(parent: File, convert: (ByteArray) -> ByteArray,
                router: Router = Router(),
                writer: NextScene = NextScene(), val storyId: Int = 0,
                speech: StorySpeech? = null,
                tenPages: Boolean = false,
                private val layout: SheetLayout? = null,
                split: (ByteArray, SheetLayout) -> List<ByteArray> = ::splitSheet,
                speechSession: (() -> (() -> Boolean))? = null) {
    // Keep old ten-page journals and the original single-image fixtures readable.
    private val planned = tenPages || layout != null
    companion object {
        const val BUFFER = StoryPage.BATCH_SIZE
        internal const val MAX_PLAN = 16
        internal const val MAX_WINDOW = MAX_PLAN * 2
        const val REFILL_AT = 5
        private const val DRAW_LANES = 3

        fun measured(parent: File, storyId: Int, convert: (ByteArray) -> ByteArray,
                     speechSession: () -> (() -> Boolean), mark: (String) -> Unit): MapleBook {
            val transport = { path: String, body: ByteArray?, key: String? ->
                timedRequest(path, body, key, mark)
            }
            return MapleBook(parent, convert, Router(transport), NextScene(transport), storyId,
                StorySpeech(File(parent, storyFolder(storyId)), storyId), layout = SheetLayout.DEFAULT,
                speechSession = speechSession)
        }
    }

    private val archive = StoryArchive(parent, storyId)
    private val ledger = GenerationLedger(archive) { filling?.first }
    private val planner = StoryPlanner(archive, ledger, writer, planned, speech != null, layout)
    private val narration = StoryNarration(archive, speech, speechSession)
    private val pictures = IllustrationGenerator(archive, ledger, narration, router, convert, split, planned, layout)

    val folder = archive.folder
    val count get() = archive.count
    val visibleLimit get() = archive.visibleLimit
    fun neighbor(slot: Int, forward: Boolean) = archive.neighbor(slot, forward)
    fun turnTarget(parent: Int) = archive.turnTarget(parent)
    fun isOffered(n: Int) = archive.isOffered(n)
    fun isVisible(n: Int) = archive.isVisible(n)
    fun isSetEnd(slot: Int) = archive.isSetEnd(slot)
    fun hasPreview(parent: Int) = archive.hasPreview(parent)
    fun restorePosition(slot: Int) = archive.restorePosition(slot)
    fun onContinuation(root: Int, page: Int) = archive.onContinuation(root, page)
    fun narration(n: Int, done: (File?) -> Unit) = narration.load(n, done)
    fun page(n: Int) = archive.page(n)
    fun inferences(page: Int? = null) = archive.inferences(page)
    fun details() = archive.details()
    internal fun openingOnly() = archive.openingOnly()

    internal fun rejectedOpening() = count == 0 && ledger.exhausted(0)

    internal fun retireRejectedOpening(previous: Int): Boolean {
        if (!rejectedOpening()) return false
        archive.file(0, "skipped").writeSafely(previous.toString().toByteArray())
        archive.sync()
        return true
    }

    fun status(): String {
        val (spend, unknown, pending) = ledger.charges()
        val snapshot = archive.index
        val tail = archive.tail(snapshot)
        val extra = if (tail.size > 1) " readyFrom=${tail.first() + 1} buffered=${tail.size - 1}" else ""
        // Audio for every cell can be billed before the sheet commits a single page.
        val open = snapshot.pages.size
        val lastSpeech = open + (archive.sheetSize(open) - 1).coerceAtLeast(0)
        return "pages=${snapshot.visibleCount} pending=$pending spendMicros=$spend unknownPrices=$unknown" +
            narration.status(lastSpeech) + extra
    }

    private class Refill(val first: Int, val root: Int, val tip: Int, val speechVisit: Any) {
        val calls = RefillCalls()
        val failed = AtomicBoolean()
        var changed = CompletableFuture<Unit>()
        fun notifyReaders() {
            val previous = changed
            changed = CompletableFuture()
            previous.complete(Unit)
        }
    }
    @Volatile private var filling: Refill? = null

    // No disk, network or journal lock on the input thread. An in-flight
    // speculative POST may still be charged. Its slot is never reused.
    fun supersedeWindow() {
        narration.supersede()
        filling?.calls?.cancel()
    }

    /** Disk lane. Wait only for the requested slot, never for the rest of a refill. */
    fun awaitCached(parent: Int, cancelled: CompletableFuture<Unit> = CompletableFuture(),
                    current: () -> Boolean): Int? {
        var waitingFor: Refill? = null
        while (!cancelled.isDone && current()) {
            val change = synchronized(this) {
                if (cancelled.isDone) return null
                offerCached(parent) { current() && !cancelled.isDone }?.let { return it }
                // An uncertain charge must never turn the SAME tap into another POST.
                check(waitingFor?.failed?.get() != true)
                val job = filling ?: return null
                if (!onContinuation(job.root, parent) || archive.tail(archive.index).lastOrNull() != parent) return null
                waitingFor = job
                job.changed
            }
            CompletableFuture.anyOf(cancelled, change).get(180, TimeUnit.SECONDS)
        }
        return null
    }

    @Synchronized private fun offerCached(parent: Int, current: () -> Boolean) =
        archive.offerCached(parent, current)

    // The visible plan sets a fixed high-water mark. Completing a background
    // sheet cannot move that boundary or recursively schedule another plan.
    fun prepareWindow(parent: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) {
        prepareWindow(parent, key, ready, {}, progress)
    }

    fun prepareWindow(parent: Int, key: () -> String, ready: () -> Boolean, started: () -> Unit,
                      progress: (String) -> Unit) {
        if (layout != null) return prepareSheets(layout, parent, key, ready, started, progress)
        val job: Refill
        val missing: Int
        synchronized(this) {
            val path = archive.tail(archive.index)
            if (filling != null || path.firstOrNull() != parent || !isVisible(parent) ||
                path.size - 1 > REFILL_AT || archive.draftParent(count) != null ||
                ledger.charges().pending || !ready()) return
            missing = BUFFER - (path.size - 1)
            job = Refill(count, parent, path.last(), narration.visit)
            filling = job
        }
        val pool = Executors.newFixedThreadPool(DRAW_LANES)
        val flights = ArrayDeque<java.util.concurrent.Future<*>>()
        val completed = mutableMapOf<Int, ArchivePage>()
        var publish = job.first
        val active = { !job.failed.get() && !job.calls.cancelled && ready() }
        try {
            started()
            val history = archive.history(job.tip).map(archive::ancestor).toMutableList()
            val depth = archive.index.depths[job.tip]
            var script = if (planned) planner.continuation(job.tip, job.first) else null
            val available = script?.let { it.first + BUFFER - job.first } ?: BUFFER
            for (offset in 0 until minOf(missing, available)) {
                if (flights.size == DRAW_LANES) flights.removeFirst().get()
                if (!active() || archive.dir.usableSpace < 96L * 1024 * 1024) break
                val n = job.first + offset
                val from = if (offset == 0) job.tip else n - 1
                val anchor = synchronized(this) {
                    check(count == n)
                    archive.reserveBatchSlot(n, from)
                    if (publish == job.first) job.tip else publish - 1
                }
                val plan = if (planned) {
                    if (script == null) {
                        progress("writing")
                        script = job.calls.scope {
                            planner.newBatch(n, from, history, depth + 2, key, active, null, background = true)
                        }
                        script.pages.first()
                    } else {
                        planner.share(n, from, script)
                    }
                } else {
                    // Historical one-page comparison mode for the host fixtures.
                    progress("writing")
                    job.calls.scope {
                        planner.planDraft(n, from, key, active, history.takeLast(NextScene.HISTORY_SIZE), depth + offset + 2)
                    }.also { history.add(it) }
                }
                val hideText = script?.privateText == true
                val setEnd = script?.endsAt(n) ?: true
                if (!active()) break
                // Failed draws stop the refill, but the already published prefix
                // still needs its voice. Holes and orphaned descendants stay null.
                val speechReady = {
                    job.speechVisit === narration.visit && !job.calls.cancelled && ready() &&
                        (!job.failed.get() || archive.pages.getOrNull(n) != null)
                }
                narration.start(n, key, speechReady, hideText, job.calls) { plan }
                flights.addLast(pool.submit {
                    try {
                        val page = pictures.draft(n, from, anchor, plan, setEnd, key, active, hideText, job.calls)
                        synchronized(this) {
                            completed[n] = page
                            // Ordered publication keeps the first page usable even when the
                            // following writer or draw takes much longer.
                            while (true) {
                                val next = completed.remove(publish) ?: break
                                archive.completeBatchSlot(publish++, next)
                                job.notifyReaders()
                            }
                        }
                    } catch (e: Exception) {
                        job.failed.set(true)
                        throw e
                    }
                })
            }
        } catch (e: Exception) {
            job.failed.set(true)
            throw e
        } finally {
            pool.shutdown()
            try {
                for (flight in flights) runCatching { flight.get() }.onFailure { job.failed.set(true) }
            } finally {
                synchronized(this) {
                    filling = null
                    job.notifyReaders()
                }
            }
        }
        check(!job.failed.get())
    }

    private fun prepareSheets(grid: SheetLayout, parent: Int, key: () -> String,
                              ready: () -> Boolean, started: () -> Unit, progress: (String) -> Unit) {
        val job: Refill
        val limit: Int
        synchronized(this) {
            val path = archive.tail(archive.index)
            if (filling != null || path.firstOrNull() != parent || !isVisible(parent) ||
                ledger.charges().pending || !ready()) return
            // A split may have been interrupted after delivery. Reuse only a
            // settled raw sheet for this exact continuation. Never replay a POST.
            val reserved = archive.draftParent(count)
            if (reserved != null && (reserved != path.last() || archive.sheetSize(count) != grid.cells ||
                    !archive.file(count, "raw").isFile || !archive.file(count, "bill-draw").isFile ||
                    !archive.file(count, "scene").isFile || archive.file(count, "directed").exists())) return
            val owner = if (archive.file(parent, "bill-plan").isFile) archive.planOwner(parent) else parent
            limit = if (archive.sheetSize(owner) == grid.cells) {
                require(parent - owner in 0 until grid.batchSize)
                Math.addExact(owner, 2 * grid.batchSize)
            } else {
                // Read out any legacy drafts before buying the first whole set.
                if (path.size > 1) return
                Math.addExact(count, grid.batchSize)
            }
            if (count >= limit || (limit - count) % grid.cells != 0) return
            job = Refill(count, parent, path.last(), narration.visit)
            filling = job
        }
        val active = { !job.calls.cancelled && job.speechVisit === narration.visit && ready() }
        try {
            started()
            var tip = job.tip
            while (count < limit && active() && archive.dir.usableSpace >= 96L * 1024 * 1024) {
                val first = count
                if (archive.draftParent(first) == null) archive.reserveDraft(first, tip)
                generate(first, tip, key, active, progress, null, job)
                check(count == first + grid.cells)
                tip = count - 1
            }
        } catch (error: Exception) {
            job.failed.set(true)
            throw error
        } finally {
            synchronized(this) {
                filling = null
                job.notifyReaders()
            }
        }
    }

    /** Worker only. No chaining from a draft. A second enqueue can never buy the same page. */
    @Synchronized fun prepareNext(parent: Int, key: () -> String, ready: () -> Boolean,
                                  progress: (String) -> Unit) {
        val n = count
        if (n == 0 || parent != n - 1 || archive.pages[parent]?.draft != false ||
            archive.draftParent(n) != null || !ready()) return
        archive.reserveDraft(n, parent)
        advanceFrom(n, parent, key, ready, progress)
    }

    /** Resolve a real tap on the same serial worker as preparation. Read the index
     * here, since a draw in flight at tap time may just have committed. */
    @Synchronized fun turnFrom(parent: Int, key: () -> String, ready: () -> Boolean,
                               progress: (String) -> Unit): Int =
        turn(parent, null, key, ready, progress)

    /** Only locally approved story words. Never reuse a speculative plan for an explicit idea. */
    @Synchronized fun voiceTurnFrom(from: Int, suggestion: String, key: () -> String, ready: () -> Boolean,
                                    progress: (String) -> Unit): Int {
        require(primer.StoryWords.suggestion(suggestion) == suggestion)
        return turn(from, suggestion, key, ready, progress)
    }

    private fun turn(parent: Int, suggestion: String?, key: () -> String, ready: () -> Boolean,
                     progress: (String) -> Unit): Int {
        require(isVisible(parent))
        check(ready())
        seen(parent)
        check(filling == null)
        if (suggestion == null) offerCached(parent, ready)?.let { progress("cached"); return it }
        check(ready())
        val unfinished = archive.draftParent(count)
        if (unfinished != null && (suggestion != null || unfinished != parent ||
                !Files.notExists(archive.file(count, "directed").toPath()) || (planned && ledger.exhausted(count)))) {
            // A branch away from an interrupted draft must not inherit its text,
            // reference picture, in-flight audio or uncertain payment.
            archive.abandonDraft()
        }
        val n = count
        if (suggestion != null || (archive.draftParent(n) == null && listOf("bill-plan", "scene", "parent", "bill-draw")
                .none { archive.file(n, it).exists() })) archive.reserveDraft(n, parent, directed = suggestion != null)
        generate(n, parent, key, ready, progress, suggestion)
        archive.offerDraft(n)
        return n
    }

    /** A focus interruption during the swirl must leave a reusable, paid draft. */
    @Synchronized fun seen(n: Int) = archive.seen(n)

    /** Worker only. One illustration request per call, no generation from read, wake or restart. */
    fun advance(n: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) =
        advanceFrom(n, n - 1, key, ready, progress)

    @Synchronized fun advanceFrom(n: Int, parent: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) =
        generate(n, parent, key, ready, progress, null)

    private fun generate(n: Int, parent: Int, key: () -> String, ready: () -> Boolean,
                         progress: (String) -> Unit, suggestion: String?, job: Refill? = null) {
        check(n == count && ready())
        check(suggestion != null || Files.notExists(archive.file(n, "directed").toPath()))
        require(if (n == 0) parent == -1 else isVisible(parent) ||
            (job != null && job === filling && archive.pages.getOrNull(parent) != null))
        archive.draftParent(n)?.let { require(it == parent) }
        val drawing = planner.prepare(n, parent, key, ready, progress, suggestion, job?.calls)
        val cells = pictures.draw(n, parent, drawing, key, ready, progress, suggestion != null, job?.calls)
        if (cells.size == 1) {
            archive.appendSingle(n, cells.single())
        } else synchronized(this) {
            archive.appendSheet(n, cells)
            job?.notifyReaders()
        }
    }
}
