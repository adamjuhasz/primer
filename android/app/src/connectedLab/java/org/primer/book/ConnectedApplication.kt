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

class ConnectedApplication : ReaderApplication(), ReaderLibrary {
    override fun exitToLauncher(activity: BookActivity) = activity.openSystemLauncher()
    @Volatile private var lastTurn: TurnTiming? = null
    private val library by lazy {
        StoryLibrary(noBackupFilesDir) { id ->
            MapleBook.measured(noBackupFilesDir, id, ::convert) { stage ->
                lastTurn?.takeIf { it.storyId == id }?.mark("$state-$stage")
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
    private val sideClick = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            cancelSingleClick()
            val activity = reader ?: return
            if (intent.action != "$packageName.SIDE_CLICK" || intent.`package` != packageName ||
                !activity.activeReader() || resetting.get() || !runCatching { lockedAndAwake() }.getOrDefault(false)) {
                clicks = SideClicks()
                return
            }
            val session = activity.activeSince
            val reset = clicks.click(session, intent.getLongExtra("down", -1),
                intent.getLongExtra("up", -1), SystemClock.uptimeMillis())
            if (clicks.pendingSingle) {
                val advance = activity.pendingSideTap() ?: return
                singleClick = Runnable {
                    singleClick = null
                    if (reader === activity && !resetting.get() &&
                        runCatching { lockedAndAwake() }.getOrDefault(false)) advance()
                }.also { main.postDelayed(it, SideClicks.SINGLE_DELAY_MS) }
            }
            if (!reset) return
            if (!resetting.compareAndSet(false, true)) return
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
                        if (cache !== previous) reader?.storyChanged()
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
        val archive = cache
        return object : GrowingStory {
            override fun createSound() = FireflySound.create(this@ConnectedApplication)
            override fun createNarration() = StoryNarrator(archive::narration)
            override fun hasIllustration(page: Int) = page in 0 until archive.count
            override val packId = archive.folder
            override val revision = 1
            override val pageCount get() = maxOf(1, archive.count)
            override fun page(index: Int) = if (archive.count == 0) illustrate(0) else archive.page(index)
            override fun markFrame(page: Int, stage: String) =
                lastTurn?.takeIf { archive === cache && it.storyId == archive.storyId && it.page == page }
                    ?.mark(stage) ?: false
            override fun neighbor(page: Int, forward: Boolean) = archive.neighbor(page, forward)
            override fun requestNext(from: Int, done: (Boolean) -> Unit) =
                archive === cache && from in 0 until archive.count && submit(archive.count, from, done)
        }
    }

    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        if (activity !is BookActivity) return
        reader = activity
        clicks = SideClicks()
        val filter = IntentFilter("$packageName.SIDE_CLICK")
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(sideClick, filter, "android.permission.DUMP", main, Context.RECEIVER_EXPORTED)
        } else {
            registerReceiver(sideClick, filter, "android.permission.DUMP", main)
        }
    }

    override fun onActivityPaused(activity: Activity) {
        if (reader === activity) {
            cancelSingleClick()
            unregisterReceiver(sideClick)
            clicks = SideClicks()
        }
        super.onActivityPaused(activity)
    }

    override fun onActivityDestroyed(activity: Activity) {
        if (activity === reader) reader = null
        super.onActivityDestroyed(activity)
    }

    fun status() = "keyStored=${vault.saved()} state=$state " +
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

    private fun submit(page: Int, from: Int, done: (Boolean) -> Unit): Boolean {
        if (resetting.get() || !running.compareAndSet(false, true)) return false
        val source = cache
        val timing = TurnTiming(source.storyId, page)
        lastTurn = timing
        state = "starting"
        worker.execute {
            var success = false
            try {
                timing.mark("worker")
                check(vault.saved())
                source.advanceFrom(page, from, vault::load, { source === cache && !resetting.get() && lockedAndAwake() }) {
                    if (source === cache) state = it
                    timing.mark(it)
                }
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
                    if (source === cache && !resetting.get()) done(success)
                }
            }
        }
        return true
    }
}
