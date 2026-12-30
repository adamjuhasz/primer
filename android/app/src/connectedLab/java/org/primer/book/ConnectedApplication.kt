package org.primer.book

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.SystemClock
import primer.ButtonEvent
import primer.SideClicks
import android.os.Handler
import android.os.Looper
import org.primer.illustrations.*
import primer.content.PageSource
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

open class ConnectedApplication : ReaderApplication(), ReaderLibrary {
    override val diagnostics = if (ALLOW_SHELL_HISTORY) ReaderDiagnostics(SystemClock::elapsedRealtime) else null
    override fun exitToLauncher(activity: BookActivity) = activity.openSystemLauncher()
    @Volatile private var lastTurn: TurnTiming? = null
    private val lookahead = NextPageGate()
    @Volatile private var playback = Any()
    private val library by lazy {
        StoryLibrary(noBackupFilesDir) { id ->
            MapleBook.measured(noBackupFilesDir, id, ::convert, ::speechSession) { stage ->
                if (!state.startsWith("ahead-")) lastTurn?.takeIf { it.storyId == id }?.mark("$state-$stage")
            }
        }
    }
    private val cache get() = library.current
    private val resetting = AtomicBoolean()
    private val main = Handler(Looper.getMainLooper())
    private var clicks = SideClicks()
    private var singleClick: Runnable? = null
    private fun cancelSingleClick() {
        singleClick?.let { main.removeCallbacks(it) }
        singleClick = null
    }
    // Only voiceLab can arm a microphone.
    internal open fun armVoice(activity: BookActivity, firstUp: Long, raw: Boolean) {}
    internal open fun voiceEdge(activity: BookActivity, phase: String, first: Long, down: Long, at: Long, raw: Boolean) {}
    internal open fun clearPressInterval() {}
    internal open val voiceEnabled: Boolean get() = false
    internal open fun voiceStatus(): String = ""

    private fun eligible(activity: BookActivity) = reader === activity && activity.acceptsSideButton() &&
        !resetting.get() && runCatching { lockedAndAwake() }.getOrDefault(false)

    private var rawProtocol: Boolean? = null
    // An event already on its way when the page changes belongs to the old visit.
    private var interruptedAt = -1L
    private val buttons = ReaderButtonGestures(
        scheduler = ButtonHandler(main),
        preparePage = { event ->
            cancelVoice()
            reader?.takeIf { it.activeSince == event.session }?.let {
                prepareSideTap(it, event.eventTime, raw = true)
            }
        },
        newStory = { event -> reader?.let { resetStory(it, event.session) } },
        voice = { phase, firstUp, event ->
            reader?.takeIf { it.activeSince == event.session }?.let {
                voiceEdge(it, phase, firstUp, event.downTime, event.eventTime, raw = true)
                if (phase == "click") cancelVoice()
            }
        },
        cancelSpeech = ::clearSpeech
    )

    private fun clearSpeech() {
        clearPressInterval()
        cancelVoice()
    }

    override fun cancelButtonGestures() {
        interruptedAt = SystemClock.uptimeMillis()
        cancelSingleClick()
        buttons.detector.cancel()
        clearSpeech()
        clicks = SideClicks()
        rawProtocol = null
    }

    override fun interruptPlayback(activity: BookActivity) {
        if (reader !== activity) return
        // The exit slider keeps window focus. Invalidate queued synthesis and
        // refills here too, without touching the archive on the main thread.
        playback = Any()
        lookahead.clear()
        cancelButtonGestures()
    }

    private val sideClick = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            val raw = intent.action == "$packageName.SIDE_KEY_V2"
            if ((raw || voiceEnabled) &&
                (Build.VERSION.SDK_INT < 34 || sentFromUid != android.os.Process.SYSTEM_UID)) return
            val activity = reader ?: return
            val down = intent.getLongExtra("down", -1)
            if (down >= 0 && down <= interruptedAt) return
            val phase = intent.getStringExtra("phase")
            if (intent.`package` != packageName || !eligible(activity) ||
                activity.waitForNarration(cue = !raw || phase == "down")) {
                cancelButtonGestures()
                return
            }
            if (rawProtocol != null && rawProtocol != raw) {
                cancelButtonGestures()
                return
            }
            rawProtocol = raw
            when (intent.action) {
                "$packageName.SIDE_KEY_V2" -> {
                    val event = ButtonEvent.from(phase, down,
                        intent.getLongExtra("at", -1), activity.activeSince,
                        intent.getLongExtra("previousDown", Long.MIN_VALUE),
                        intent.getLongExtra("continueUntil", Long.MIN_VALUE))
                    // Policy cancel is per press. Advancing the page/focus cutoff
                    // here would also swallow a fresh DOWN already in transit.
                    buttons.detector.onButtonEvent(event)
                }
                "$packageName.SIDE_VOICE" -> if (voiceEnabled) legacyButton(activity,
                    phase ?: "cancel", intent.getLongExtra("first", -1),
                    down, intent.getLongExtra("at", -1))
                "$packageName.SIDE_CLICK" -> legacyButton(activity, "click", -1, down, intent.getLongExtra("up", -1))
            }
        }
    }

    // Stage 4 and older send classified events. Never feed these into the raw detector.
    private fun legacyButton(activity: BookActivity, phase: String, first: Long, down: Long, at: Long) {
        cancelSingleClick()
        if (phase != "click" && phase != "down") clicks = SideClicks()
        voiceEdge(activity, phase, first, down, at, raw = false)
        if (phase != "click") return
        cancelVoice()
        val session = activity.activeSince
        val reset = clicks.click(session, down, at, SystemClock.uptimeMillis())
        if (clicks.pendingSingle) {
            val advance = prepareSideTap(activity, at, raw = false) ?: return
            singleClick = object : Runnable {
                override fun run() {
                    if (singleClick !== this) return
                    singleClick = null
                    advance()
                }
            }.also { main.postDelayed(it, SideClicks.SINGLE_DELAY_MS) }
        }
        if (reset) resetStory(activity, session)
    }

    private fun prepareSideTap(activity: BookActivity, at: Long, raw: Boolean): (() -> Unit)? {
        val session = activity.activeSince
        val advance = activity.pendingSideTap() ?: return null
        if (!running.busy()) armVoice(activity, at, raw)
        return {
            if (activity.activeSince == session && eligible(activity)) {
                cancelVoice()
                advance()
            }
        }
    }

    private fun resetStory(activity: BookActivity, session: Long) {
        if (activity.activeSince != session || !eligible(activity) || !activity.canResetStory()) return
        if (!resetting.compareAndSet(false, true)) return
        lookahead.clear()
        activity.beginStoryReset()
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
                check(vault.saved())
                val active = { activity.activeSince == session && lockedAndAwake() }
                val changed = library.reset(vault::load, active) {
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
                main.post {
                    timing.mark("main")
                    resetting.set(false)
                    if (cache !== previous) {
                        if (reader === activity && activity.activeSince == session) {
                            lookahead.expect(cache.storyId, 0, session)
                        }
                        reader?.storyChanged()
                    }
                    else activity.cancelStoryReset(session)
                }
            }
        }
    }

    fun timing() = lastTurn?.summary() ?: "idle"
    private fun convert(bytes: ByteArray) = normalize(bytes)
    private val vault by lazy { Vault(noBackupFilesDir) }
    // Only the writer lane reserves new archive slots. A slow image must never
    // queue a tap behind the rest of the batch.
    private val worker = Executors.newSingleThreadExecutor()
    private val cachedTurns = Executors.newSingleThreadExecutor()
    // Only the cache lane reads or replaces this barrier. It opens as soon
    // as the refill has registered, even while the first HTTP call is pending.
    private var queuedRefill: CompletableFuture<Unit>? = null
    @Volatile private var reader: BookActivity? = null
    private val running = TurnRequests()
    @Volatile private var state = "offline"

    private fun speechSession(): () -> Boolean {
        val activity = reader
        val session = activity?.activeSince ?: -1L
        val visit = playback
        return {
            visit === playback && activity != null && session >= 0 && reader === activity && activity.activeSince == session &&
                lockedAndAwake()
        }
    }

    override fun pages(): PageSource {
        // Edition.open runs on the storage worker, including initial archive verification.
        applyStartupBrightness()
        val archive = cache
        return object : GrowingStory {
            override fun createSound() = FireflySound.create(this@ConnectedApplication)
            override fun createNarration() = StoryNarrator(archive::narration, diagnostics)
            override fun hasIllustration(page: Int) = archive.isVisible(page)
            override fun hasPreview(page: Int) = archive.hasPreview(page)
            override fun isSetEnd(page: Int) = archive.isSetEnd(page)
            override val packId = archive.folder
            override val revision = 1
            override val pageCount get() = maxOf(1, archive.visibleLimit)
            override fun page(index: Int) = if (archive.count == 0) illustrate(0) else archive.page(index)
            override fun markFrame(page: Int, stage: String) =
                lastTurn?.takeIf { archive === cache && it.storyId == archive.storyId && it.page == page }
                    ?.mark(stage) ?: false
            override fun neighbor(page: Int, forward: Boolean) = archive.neighbor(page, forward)
            override fun turnTarget(page: Int) = archive.turnTarget(page)
            override fun pageVisible(page: Int) = presented(archive, page)
            override fun publishPosition(page: Int): Boolean {
                if (archive.isOffered(page)) archive.seen(page)
                return archive.isVisible(page) && !archive.isOffered(page)
            }
            override fun restorePosition(slot: Int) = archive.restorePosition(slot)
            override fun requestNext(from: Int, idea: String?, automatic: Boolean, cancelled: CompletableFuture<Unit>,
                                     current: () -> Boolean, done: (Boolean) -> Unit) =
                archive === cache && archive.isVisible(from) &&
                    submit(archive.count, from, idea, cancelled, current, automatic, done)
        }
    }

    // A newly displayed page may refill the buffer. History, resume and a
    // background completion cannot schedule more work by themselves.
    private fun presented(source: MapleBook, page: Int) {
        if (source !== cache || resetting.get()) return
        val activity = reader ?: return
        val session = activity.activeSince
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
                        source === cache && !resetting.get() && reader === activity &&
                            activity.activeSince == session &&
                            lookahead.continuing(source.storyId, session) { source.onContinuation(page, it) } &&
                            lockedAndAwake()
                    }
                    if (!ready()) return@refill
                    source.prepareWindow(page, vault::load, ready, { started.complete(Unit) }) { state = "ahead-$it" }
                    state = "ahead-complete"
                } catch (e: CatalogUnavailable) {
                    state = "ahead-http-${e.status}"
                } catch (_: Exception) {
                    state = "ahead-stopped"
                } finally {
                    started.complete(Unit)
                }
            }
        }
    }

    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        if (activity !is BookActivity) return
        cancelButtonGestures()
        reader = activity
        val filter = IntentFilter("$packageName.SIDE_CLICK")
        if (voiceEnabled) filter.addAction("$packageName.SIDE_VOICE")
        if (Build.VERSION.SDK_INT >= 34) filter.addAction("$packageName.SIDE_KEY_V2")
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(sideClick, filter, "android.permission.DUMP", main, Context.RECEIVER_EXPORTED)
        } else {
            registerReceiver(sideClick, filter, "android.permission.DUMP", main)
        }
    }

    override fun onActivityPaused(activity: Activity) {
        if (reader === activity) {
            lookahead.clear()
            cancelButtonGestures()
            unregisterReceiver(sideClick)
        }
        super.onActivityPaused(activity)
    }

    override fun onActivityDestroyed(activity: Activity) {
        if (activity === reader) reader = null
        super.onActivityDestroyed(activity)
    }

    fun status() = voiceStatus() + "keyStored=${vault.saved()} state=$state " +
        runCatching { cache.let { "${it.status()} story=${it.storyId}" } }.getOrDefault("cache=invalid")

    fun details() = runCatching { cache.details() }.getOrDefault("invalid")
    fun archive(id: Int?) = if (id == null) cache else library.archive(id)

    fun provision(value: String) {
        check(lockedAndAwake() && !vault.saved() && !noBackupFilesDir.resolve("charges").exists())
        vault.save(value)
        check(vault.load() == value)
        generate()
    }

    // Only the privileged setup command can start the initial run.
    fun generate() {
        val captured = reader
        val session = captured?.activeSince
        check(vault.saved() && cache.count == 0 && submit(0, -1) { success ->
            if (success) reader?.refreshPictures(narrate = reader === captured && captured != null &&
                captured.activeSince >= 0 && captured.activeSince == session)
        })
    }

    private fun submit(page: Int, from: Int, idea: String? = null,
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
        val activity = reader
        val session = activity?.activeSince ?: -1L
        val timing = TurnTiming(source.storyId, page)
        val ready = {
            !cancelled.isDone && source === cache && !resetting.get() && current() && (from < 0 ||
                (reader === activity && session >= 0 && activity?.activeSince == session)) && lockedAndAwake()
        }
        fun finish(success: Boolean) {
            if (success) {
                timing.mark("ready")
                if (source === cache) state = "complete"
            }
            main.post {
                timing.mark("main")
                if (running.finish(ticket) && source === cache && !resetting.get()) {
                    if (success && activity != null && reader === activity && activity.activeSince == session) {
                        lookahead.expect(source.storyId, timing.page, session)
                    }
                    done(success)
                }
            }
        }
        fun generateTurn() = worker.execute {
            try {
                check(ready() && vault.saved())
                val progress: (String) -> Unit = { stage ->
                    if (source === cache) state = stage
                    timing.mark(stage)
                }
                ticket.fetch {
                    if (from < 0) source.advance(0, vault::load, ready, progress)
                    else if (idea != null) timing.page = source.voiceTurnFrom(from, idea, vault::load, ready, progress)
                    else timing.page = source.turnFrom(from, vault::load, ready, progress)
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
                        CompletableFuture.anyOf(cancelled, it).get(180, java.util.concurrent.TimeUnit.SECONDS)
                        source.awaitCached(from, cancelled, ready)
                    }
                } else null
                if (hit != null) {
                    timing.page = hit
                    timing.mark("cached")
                    finish(ready())
                } else if (automatic) {
                    // Autoplay can wait on an existing refill. A failed refill must
                    // never be replayed as a new, paid foreground turn.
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
