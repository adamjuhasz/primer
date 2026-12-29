package org.primer.book

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.SystemClock
import primer.SideClicks
import android.os.Handler
import android.os.Looper
import org.primer.illustrations.*
import primer.content.PageSource
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

open class ConnectedApplication : ReaderApplication(), ReaderLibrary {
    override fun exitToLauncher(activity: BookActivity) = activity.openSystemLauncher()
    @Volatile private var lastTurn: TurnTiming? = null
    private val lookahead = NextPageGate()
    private val library by lazy {
        StoryLibrary(noBackupFilesDir) { id ->
            MapleBook.measured(noBackupFilesDir, id, ::convert) { stage ->
                if (!state.startsWith("ahead-")) lastTurn?.takeIf { it.storyId == id }?.mark("$state-$stage")
            }
        }
    }
    private val cache get() = library.current
    private val resetting = AtomicBoolean()
    private var clicks = SideClicks()
    private var singleClick: Runnable? = null
    private fun cancelSingleClick() {
        singleClick?.let { main.removeCallbacks(it) }
        singleClick = null
    }
    // Implemented only by voiceLab. A single or a triple still uses the original reducer.
    internal open fun armVoice(activity: BookActivity, firstUp: Long) {}
    internal open fun voiceEdge(activity: BookActivity, event: Intent) {}
    internal open val voiceEnabled: Boolean get() = false
    internal open fun voiceStatus(): String = ""

    private val sideClick = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (voiceEnabled && (Build.VERSION.SDK_INT < 34 || sentFromUid != android.os.Process.SYSTEM_UID)) return
            val edge = voiceEnabled && intent.action == "$packageName.SIDE_VOICE"
            cancelSingleClick()
            val activity = reader ?: return
            if ((!edge && intent.action != "$packageName.SIDE_CLICK") || intent.`package` != packageName ||
                !activity.activeReader() || resetting.get() || !runCatching { lockedAndAwake() }.getOrDefault(false)) {
                cancelVoice()
                clicks = SideClicks()
                return
            }
            if (edge) {
                // Keep the first click for a normal second release, including a possible triple.
                if (intent.getStringExtra("phase") != "down") clicks = SideClicks()
                voiceEdge(activity, intent)
                return
            }
            cancelVoice()
            val session = activity.activeSince
            val reset = clicks.click(session, intent.getLongExtra("down", -1),
                intent.getLongExtra("up", -1), SystemClock.uptimeMillis())
            if (clicks.pendingSingle) {
                val advance = activity.pendingSideTap() ?: return
                if (!running.get()) armVoice(activity, intent.getLongExtra("up", -1))
                singleClick = Runnable {
                    singleClick = null
                    cancelVoice()
                    if (reader === activity && !resetting.get() &&
                        runCatching { lockedAndAwake() }.getOrDefault(false)) advance()
                }.also { main.postDelayed(it, SideClicks.SINGLE_DELAY_MS) }
            }
            if (!reset) return
            if (!resetting.compareAndSet(false, true)) return
            lookahead.clear()
            activity.beginStoryReset()
            val previous = cache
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
                        state = it
                        timing.mark(it)
                    }
                    state = if (changed) "reset" else "inactive"
                    if (changed) timing.mark("ready")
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
    }
    fun timing() = lastTurn?.summary() ?: "idle"
    private fun convert(bytes: ByteArray) = normalize(bytes)
    private val vault by lazy { Vault(noBackupFilesDir) }
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var reader: BookActivity? = null
    private val running = AtomicBoolean()
    @Volatile private var state = "offline"

    override fun pages(): PageSource {
        // Edition.open runs on the storage worker, including initial archive verification.
        applyStartupBrightness()
        val archive = cache
        return object : GrowingStory {
            override fun createSound() = FireflySound.create(this@ConnectedApplication)
            override fun createNarration() = StoryNarrator(archive::narration)
            override fun hasIllustration(page: Int) = archive.isVisible(page)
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
            override fun requestNext(from: Int, idea: String?, current: () -> Boolean, done: (Boolean) -> Unit) =
                archive === cache && archive.isVisible(from) && submit(archive.count, from, idea, current, done)
        }
    }

    // Keep the same serial worker for taps and preparation. A tap while a draft
    // is in flight queues behind it, then opens the result without a second POST.
    private fun presented(source: MapleBook, page: Int) {
        if (source !== cache || resetting.get()) return
        val activity = reader ?: return
        val session = activity.activeSince
        val prepare = lookahead.visible(source.storyId, page, session)
        if (!prepare && !source.isOffered(page)) return
        worker.execute {
            try {
                source.seen(page)
                if (!prepare) return@execute
                val ready = {
                    source === cache && !resetting.get() && reader === activity &&
                        activity.activeSince == session && lookahead.stillVisible(source.storyId, page, session) &&
                        lockedAndAwake()
                }
                if (!ready()) return@execute
                state = "ahead-starting"
                source.prepareNext(page, vault::load, ready) { state = "ahead-$it" }
                state = "ahead-complete"
            } catch (e: CatalogUnavailable) {
                state = "ahead-http-${e.status}"
            } catch (_: Exception) {
                state = "ahead-stopped"
            }
        }
    }

    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        if (activity !is BookActivity) return
        reader = activity
        clicks = SideClicks()
        val filter = IntentFilter("$packageName.SIDE_CLICK")
        if (voiceEnabled) filter.addAction("$packageName.SIDE_VOICE")
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(sideClick, filter, "android.permission.DUMP", main, Context.RECEIVER_EXPORTED)
        } else {
            registerReceiver(sideClick, filter, "android.permission.DUMP", main)
        }
    }

    override fun onActivityPaused(activity: Activity) {
        if (reader === activity) {
            lookahead.clear()
            cancelSingleClick()
            cancelVoice()
            unregisterReceiver(sideClick)
            clicks = SideClicks()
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

    private fun submit(page: Int, from: Int, idea: String? = null, current: () -> Boolean = { true },
                       done: (Boolean) -> Unit): Boolean {
        if (resetting.get() || !running.compareAndSet(false, true)) return false
        if (idea != null) lookahead.clear()
        val source = cache
        val activity = reader
        val session = activity?.activeSince ?: -1L
        val timing = TurnTiming(source.storyId, page)
        worker.execute {
            var success = false
            try {
                lastTurn = timing
                state = "starting"
                timing.mark("worker")
                check(vault.saved())
                val ready = {
                    source === cache && !resetting.get() && (idea == null || current()) && (from < 0 ||
                        (reader === activity && session >= 0 && activity?.activeSince == session)) && lockedAndAwake()
                }
                val progress: (String) -> Unit = { stage ->
                    if (source === cache) state = stage
                    timing.mark(stage)
                }
                if (from < 0) source.advance(0, vault::load, ready, progress)
                else if (idea != null) timing.page = source.voiceTurnFrom(from, idea, vault::load, ready, progress)
                else timing.page = source.turnFrom(from, vault::load, ready, progress)
                timing.mark("ready")
                if (source === cache) state = "complete"
                success = true
            } catch (e: CatalogUnavailable) {
                if (source === cache) state = "http-${e.status}"
            } catch (_: Exception) {
                if (source === cache) state = "stopped-$state"
            } finally {
                main.post {
                    timing.mark("main")
                    running.set(false)
                    if (source === cache && !resetting.get()) {
                        if (success && activity != null && reader === activity && activity.activeSince == session) {
                            lookahead.expect(source.storyId, timing.page, session)
                        }
                        done(success)
                    }
                }
            }
        }
        return true
    }
}
