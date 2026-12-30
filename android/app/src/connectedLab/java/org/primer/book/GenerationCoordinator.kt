package org.primer.book

import org.primer.illustrations.*
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/** A foreground identity captured before crossing onto a worker. Never look up a new
 * activity to authorize a request on behalf of an old one. */
internal class GenerationVisit(val since: Long, val current: () -> Boolean)

/** Only foreground requests can start a paid turn. An automatic advance can join a
 * refill, but cannot promote a missing or failed draft into a new purchase.
 * Main owns turn/visit claims. Cache publication and writer reservations are serial
 * on separate lanes. MapleBook rechecks the durable state under its own monitor.
 */
internal class GenerationCoordinator(
    private val books: () -> StoryLibrary,
    private val saved: () -> Boolean,
    private val key: () -> String,
    private val lockedAndAwake: () -> Boolean,
    private val main: Executor,
    private val diagnostics: ReaderDiagnostics?,
    private val worker: Executor = Executors.newSingleThreadExecutor(),
    private val cachedTurns: Executor = Executors.newSingleThreadExecutor()
) {
    private val library get() = books()
    private val cache get() = library.current
    private val lookahead = NextPageGate()
    private val resetting = AtomicBoolean()
    val inReset get() = resetting.get()
    val busy get() = running.busy()
    @Volatile var lastTurn: TurnTiming? = null
        private set
    // Only the cache lane reads or replaces this barrier. It opens as soon
    // as the refill has registered, even while the first HTTP call is pending.
    private var queuedRefill: CompletableFuture<Unit>? = null
    private val running = TurnRequests()
    @Volatile var state = "offline"
        private set

    fun interrupt() = lookahead.clear()

    fun reset(visit: GenerationVisit, begin: () -> Unit, done: (Boolean) -> Unit) {
        val session = visit.since
        if (!resetting.compareAndSet(false, true)) return
        lookahead.clear()
        begin()
        running.reset()
        val previous = cache
        previous.supersedeWindow()
        val timing = TurnTiming(previous.storyId + 1, 0)
        // Finish any outstanding POST on the same worker before drawing the seed.
        worker.execute {
            lastTurn = timing
            timing.mark("worker")
            state = "starting"
            try {
                check(saved())
                val active = { visit.current() && lockedAndAwake() }
                val changed = library.reset(key, active) {
                    timing.storyId = library.resetStoryId
                    state = it
                    timing.mark(it)
                }
                state = if (changed) "reset" else "inactive"
                if (changed) {
                    timing.storyId = cache.storyId
                    timing.mark("ready")
                }
            } catch (e: CatalogUnavailable) {
                state = "http-${e.status}"
            } catch (_: Exception) {
                state = "stopped-$state"
            } finally {
                main.execute {
                    timing.mark("main")
                    resetting.set(false)
                    val changed = cache !== previous
                    if (changed && visit.current()) lookahead.expect(cache.storyId, 0, session)
                    done(changed)
                }
            }
        }
    }

    // A newly displayed page may refill the buffer. History, resume and a
    // background completion cannot schedule more work by themselves.
    fun presented(visit: GenerationVisit, source: MapleBook, page: Int) {
        if (source !== cache || resetting.get()) return
        val session = visit.since
        val prepare = lookahead.visible(source.storyId, page, session)
        if (!prepare) {
            lookahead.clear()
            source.supersedeWindow()
        }
        if (!prepare && !source.isOffered(page)) return
        cachedTurns.execute {
            try {
                source.seen(page)
            } catch (_: Exception) {
                state = "ahead-archive"
                return@execute
            }
            if (!prepare) return@execute
            val started = CompletableFuture<Unit>()
            queuedRefill = started
            worker.execute refill@{
                try {
                    if (!lookahead.stillVisible(source.storyId, page, session)) return@refill
                    val ready = {
                        source === cache && !resetting.get() && visit.current() &&
                            lookahead.continuing(source.storyId, session) { source.onContinuation(page, it) } &&
                            lockedAndAwake()
                    }
                    if (!ready()) return@refill
                    diagnostics?.signal(ReaderSignal.REFILL)
                    source.prepareWindow(page, key, ready, { started.complete(Unit) }) { state = "ahead-$it" }
                    diagnostics?.signal(ReaderSignal.REFILL_READY)
                    state = "ahead-complete"
                } catch (e: CatalogUnavailable) {
                    diagnostics?.signal(ReaderSignal.REFILL_STOP)
                    state = "ahead-http-${e.status}"
                } catch (_: Exception) {
                    diagnostics?.signal(ReaderSignal.REFILL_STOP)
                    state = "ahead-stopped"
                } finally {
                    started.complete(Unit)
                }
            }
        }
    }

    fun submit(visit: GenerationVisit, page: Int, from: Int, idea: String? = null,
                       cancelled: CompletableFuture<Unit> = CompletableFuture(), current: () -> Boolean = { true },
                       automatic: Boolean = false,
                       done: (Boolean) -> Unit): Boolean {
        if (resetting.get()) return false
        val ticket = running.claim(from, idea != null, cancelled) ?: return false
        val source = cache
        if (idea != null) {
            lookahead.clear()
            source.supersedeWindow()
        }
        val session = visit.since
        val timing = TurnTiming(source.storyId, page)
        val ready = {
            !cancelled.isDone && source === cache && !resetting.get() && current() && (from < 0 ||
                (session >= 0 && visit.current())) && lockedAndAwake()
        }
        fun finish(success: Boolean) {
            if (success) {
                timing.mark("ready")
                if (source === cache) state = "complete"
            }
            main.execute {
                timing.mark("main")
                if (running.finish(ticket) && source === cache && !resetting.get()) {
                    if (success && visit.current()) {
                        lookahead.expect(source.storyId, timing.page, session)
                    }
                    done(success)
                }
            }
        }
        fun generateTurn() = worker.execute {
            try {
                check(ready() && saved())
                val progress: (String) -> Unit = { stage ->
                    if (source === cache) state = stage
                    timing.mark(stage)
                }
                diagnostics?.signal(ReaderSignal.GENERATE)
                ticket.fetch {
                    if (from < 0) source.advance(0, key, ready, progress)
                    else if (idea != null) timing.page = source.voiceTurnFrom(from, idea, key, ready, progress)
                    else timing.page = source.turnFrom(from, key, ready, progress)
                }
                finish(true)
            } catch (e: CatalogUnavailable) {
                if (source === cache) state = "http-${e.status}"
                finish(false)
            } catch (_: Exception) {
                if (source === cache) state = "stopped-$state"
                finish(false)
            }
        }
        cachedTurns.execute {
            lastTurn = timing
            state = "starting"
            timing.mark("worker")
            try {
                val hit = if (from >= 0 && idea == null) {
                    val scheduled = if (automatic) queuedRefill else null
                    source.awaitCached(from, cancelled, ready) ?: scheduled?.let {
                        // The narrator can finish before the worker starts.
                        // Wake as soon as this visit is cancelled or the refill registers.
                        diagnostics?.signal(ReaderSignal.WAIT_DRAFT)
                        CompletableFuture.anyOf(cancelled, it).get(180, java.util.concurrent.TimeUnit.SECONDS)
                        source.awaitCached(from, cancelled, ready)
                    }
                } else null
                if (hit != null) {
                    timing.page = hit
                    diagnostics?.signal(ReaderSignal.CACHE_HIT)
                    timing.mark("cached")
                    finish(ready())
                } else if (automatic) {
                    // Autoplay can wait on an existing refill. A failed refill must
                    // never be replayed as a new, paid foreground turn.
                    diagnostics?.signal(ReaderSignal.DRAFT_MISS)
                    state = "paused-cache"
                    finish(false)
                } else if (ready()) {
                    // A tap in history forks the story. Never sit behind a slow
                    // request for a continuation we can no longer display.
                    if (from >= 0) source.supersedeWindow()
                    generateTurn()
                } else finish(false)
            } catch (_: Exception) {
                state = "stopped-cache"
                finish(false)
            }
        }
        return true
    }
}
