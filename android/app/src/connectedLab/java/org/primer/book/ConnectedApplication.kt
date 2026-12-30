package org.primer.book

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.SystemClock
import primer.SideClicks
import android.os.Handler
import android.os.Looper
import org.primer.illustrations.*
import primer.content.PageSource
import java.util.concurrent.CompletableFuture

open class ConnectedApplication : ReaderApplication(), ReaderLibrary {
    override val diagnostics = if (ALLOW_SHELL_HISTORY) ReaderDiagnostics(SystemClock::elapsedRealtime) else null
    override fun exitToLauncher(activity: BookActivity) = activity.openSystemLauncher()
    private val generation: GenerationCoordinator by lazy {
        GenerationCoordinator({ library }, { vault.saved() }, { vault.load() }, ::lockedAndAwake,
            { main.post(it) }, diagnostics)
    }
    private val lastTurn get() = generation.lastTurn
    private val state get() = generation.state
    @Volatile private var playback = Any()
    private val library: StoryLibrary by lazy {
        StoryLibrary(noBackupFilesDir) { id ->
            MapleBook.measured(noBackupFilesDir, id, ::convert, ::speechSession) { stage ->
                if (!state.startsWith("ahead-")) lastTurn?.takeIf { it.storyId == id }?.mark("$state-$stage")
            }
        }
    }
    private val cache get() = library.current
    private val main = Handler(Looper.getMainLooper())
    private var clicks = SideClicks()
    private var singleClick: Runnable? = null
    private fun cancelSingleClick() {
        singleClick?.let { main.removeCallbacks(it) }
        singleClick = null
    }
    // Only voiceLab can arm a microphone.
    internal open fun armVoice(activity: BookActivity, anchor: Long, protocol: PrimerLink.Protocol) {}
    internal open fun voiceEdge(activity: BookActivity, phase: String, first: Long, down: Long, at: Long, raw: Boolean) {}
    internal open fun clearPressInterval() {}
    internal open val voiceEnabled: Boolean get() = false
    internal open fun voiceStatus(): String = ""

    private fun eligible(activity: BookActivity) = reader === activity && activity.acceptsSideButton() &&
        !generation.inReset && runCatching { lockedAndAwake() }.getOrDefault(false)

    private val sequence = PrimerLink.Sequence()
    // An event already on its way when the page changes belongs to the old visit.
    private var interruptedAt = -1L
    private val buttons = ReaderButtonGestures(
        scheduler = ButtonHandler(main),
        preparePage = { event ->
            cancelVoice()
            reader?.takeIf { it.activeSince == event.session }?.let {
                prepareSideTap(it, event.eventTime, checkNotNull(sequence.protocol))
            }
        },
        newStory = { event -> reader?.let { resetStory(it, event.session) } },
        voice = { phase, anchor, event ->
            reader?.takeIf { it.activeSince == event.session }?.let {
                if (phase == "down" && sequence.protocol == PrimerLink.Protocol.DIRECT) {
                    cancelVoice()
                    if (!generation.busy) armVoice(it, anchor, PrimerLink.Protocol.DIRECT)
                }
                voiceEdge(it, phase, anchor, event.downTime, event.eventTime, raw = true)
                if (phase == "click") cancelVoice()
            }
        },
        cancelSpeech = ::clearSpeech,
        protocol = { checkNotNull(sequence.protocol) }
    )

    internal fun suppressSideTap() = buttons.suppressSideTap()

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
        sequence.clear()
    }

    override fun interruptPlayback(activity: BookActivity) {
        if (reader !== activity) return
        // The exit slider keeps window focus. Invalidate queued synthesis and
        // refills here too, without touching the archive on the main thread.
        playback = Any()
        generation.interrupt()
        cancelButtonGestures()
    }

    private val sideClick = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            val api = Build.VERSION.SDK_INT
            val uid = if (Build.VERSION.SDK_INT >= 34) sentFromUid else -1
            if (!PrimerLink.accepts(intent.action, api, uid, voiceEnabled)) return
            val raw = intent.action == PrimerLink.V2 || intent.action == PrimerLink.V3
            val activity = reader ?: return
            val down = intent.getLongExtra("down", -1)
            if (down >= 0 && down <= interruptedAt) return
            val phase = intent.getStringExtra("phase")
            if (intent.`package` != PrimerLink.BOOK || !eligible(activity) ||
                activity.waitForNarration(cue = !raw || phase == "down")) {
                cancelButtonGestures()
                return
            }
            if (!sequence.accept(intent)) {
                cancelButtonGestures()
                return
            }
            when (intent.action) {
                PrimerLink.V2, PrimerLink.V3 -> {
                    val event = PrimerLink.event(intent, activity.activeSince)
                    // Policy cancel is per press. Advancing the page/focus cutoff
                    // here would also swallow a fresh DOWN already in transit.
                    buttons.detector.onButtonEvent(event)
                }
                PrimerLink.VOICE -> if (voiceEnabled) legacyButton(activity,
                    phase ?: "cancel", intent.getLongExtra("first", -1),
                    down, intent.getLongExtra("at", -1))
                PrimerLink.CLICK -> legacyButton(activity, "click", -1, down, intent.getLongExtra("up", -1))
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
            val advance = prepareSideTap(activity, at, PrimerLink.Protocol.CLASSIFIED) ?: return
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

    private fun prepareSideTap(activity: BookActivity, at: Long, protocol: PrimerLink.Protocol): (() -> Unit)? {
        val session = activity.activeSince
        val advance = activity.pendingSideTap() ?: return null
        if (protocol.speechTaps == 1 && !generation.busy) armVoice(activity, at, protocol)
        return {
            if (activity.activeSince == session && eligible(activity)) {
                cancelVoice()
                advance()
            }
        }
    }

    private fun resetStory(activity: BookActivity, session: Long) {
        if (activity.activeSince != session || !eligible(activity) || !activity.canResetStory()) return
        generation.reset(visit(activity), activity::beginStoryReset) { changed ->
            if (changed) reader?.storyChanged() else activity.cancelStoryReset(session)
        }
    }

    fun timing() = lastTurn?.summary() ?: "idle"
    private fun convert(bytes: ByteArray) = normalize(bytes)
    private val vault by lazy { Vault(noBackupFilesDir) }
    @Volatile private var reader: BookActivity? = null

    private fun visit(activity: BookActivity? = reader): GenerationVisit {
        val since = activity?.activeSince ?: -1L
        return GenerationVisit(since) { activity != null && reader === activity && activity.activeSince == since }
    }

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
            override fun pageVisible(page: Int) {
                generation.presented(visit(reader ?: return), archive, page)
            }
            override fun publishPosition(page: Int): Boolean {
                if (archive.isOffered(page)) archive.seen(page)
                return archive.isVisible(page) && !archive.isOffered(page)
            }
            override fun restorePosition(slot: Int) = archive.restorePosition(slot)
            override fun requestNext(from: Int, idea: String?, automatic: Boolean, cancelled: CompletableFuture<Unit>,
                                     current: () -> Boolean, done: (Boolean) -> Unit) =
                archive === cache && archive.isVisible(from) &&
                    generation.submit(visit(), archive.count, from, idea, cancelled, current, automatic, done)
        }
    }

    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        if (activity !is BookActivity) return
        cancelButtonGestures()
        reader = activity
        val filter = PrimerLink.filter(Build.VERSION.SDK_INT, voiceEnabled)
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(sideClick, filter, PrimerLink.PERMISSION, main, Context.RECEIVER_EXPORTED)
        } else {
            registerReceiver(sideClick, filter, PrimerLink.PERMISSION, main)
        }
    }

    override fun onActivityPaused(activity: Activity) {
        if (reader === activity) {
            generation.interrupt()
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
        check(vault.saved() && cache.count == 0 && generation.submit(visit(captured), 0, -1) { success ->
            if (success) reader?.refreshPictures(narrate = reader === captured && captured != null &&
                captured.activeSince >= 0 && captured.activeSince == session)
        })
    }
}
