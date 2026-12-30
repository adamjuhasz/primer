package org.primer.book

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.*
import android.os.*
import android.util.AtomicFile
import android.view.*
import android.window.OnBackInvokedDispatcher
import primer.Event
import primer.Mode
import primer.Reader
import primer.content.PageSource
import java.io.File
import java.util.concurrent.*

private inline fun <T> section(name: String, block: () -> T): T {
    Trace.beginSection(name)
    try { return block() } finally { Trace.endSection() }
}

internal fun bitmap(data: ByteArray): Bitmap? {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(data, 0, data.size, bounds)
    if (bounds.outWidth != 480 || bounds.outHeight != 640 || bounds.outMimeType != "image/jpeg") return null
    return BitmapFactory.decodeByteArray(data, 0, data.size, BitmapFactory.Options().apply {
        inPreferredConfig = Bitmap.Config.ARGB_8888
        inScaled = false
    })?.takeIf { it.width == 480 && it.height == 640 && it.allocationByteCount <= 4 * 1024 * 1024 }
}

private fun worker(capacity: Int) = ThreadPoolExecutor(1, 1, 10, TimeUnit.SECONDS,
    ArrayBlockingQueue(capacity), ThreadPoolExecutor.DiscardOldestPolicy()).apply {
    allowCoreThreadTimeOut(true)
}

private object Storage {
    private val io = worker(2)
    private var latestSave: Runnable? = null
    private var latestLoad: Runnable? = null

    // UI-thread submissions only. Preserve the last save before a recreation load.
    fun open(block: () -> Unit) {
        latestLoad?.let { io.remove(it) }
        latestLoad = FutureTask(Runnable(block), Unit).also { io.execute(it) }
    }
    fun position(file: AtomicFile, book: PageSource): Int = runCatching {
        file.openRead().use {
            val record = java.io.DataInputStream(it)
            if (record.readUTF() != book.packId || record.readInt() != book.revision) 0
            else {
                val slot = record.readInt()
                if (book is GrowingStory) book.restorePosition(slot) else slot.coerceIn(0, book.pageCount)
            }
        }
    }.getOrDefault(0)

    fun save(file: AtomicFile, book: PageSource, page: Int) {
        latestSave?.let { io.remove(it) }
        latestSave = Runnable {
            try {
                // Never persist a slot ahead of its publication marker. A concurrent
                // redraw may already have acknowledged the same frame on the cache lane.
                if (book is GrowingStory && !book.publishPosition(page)) return@Runnable
                val stream = file.startWrite()
                try {
                    val record = java.io.DataOutputStream(stream)
                    record.writeUTF(book.packId)
                    record.writeInt(book.revision)
                    record.writeInt(page)
                    file.finishWrite(stream)
                } catch (e: Exception) {
                    file.failWrite(stream)
                    throw e
                }
            } catch (e: Exception) { Edition.fault(e) }
        }.also { io.execute(it) }
    }
}

internal interface ReaderLibrary {
    val diagnostics: ReaderDiagnostics? get() = null
    fun pages(): PageSource?
    fun exitToLauncher(activity: BookActivity): Boolean
    fun cancelVoice(): Boolean = false
    fun cancelButtonGestures() { cancelVoice() }
    fun interruptPlayback(activity: BookActivity) { cancelButtonGestures() }
    fun deferVoiceTap(at: Long): Boolean = false
}

// Let a final transcript keep its tap. Cancelling a live recording consumes
// exactly that tap, while clearing an old status message must never eat a tap.
internal fun ReaderLibrary.consumeVoiceTap(at: Long, cue: () -> Unit): Boolean {
    if (deferVoiceTap(at)) return true
    if (!cancelVoice()) return false
    cue()
    return true
}

/** Optional extension. Offline editions continue to use the original reducer unchanged. */
internal interface GrowingStory : PageSource {
    fun pageVisible(page: Int) {}
    fun publishPosition(page: Int): Boolean
    fun restorePosition(slot: Int): Int
    fun createSound(): GenerationSound?
    fun createNarration(): PageNarration? = null
    fun hasIllustration(page: Int): Boolean = false
    fun hasPreview(page: Int): Boolean = false
    fun isSetEnd(page: Int): Boolean
    fun markFrame(page: Int, stage: String): Boolean
    fun neighbor(page: Int, forward: Boolean): Int?
    fun turnTarget(page: Int): Int? = neighbor(page, true)
    fun requestNext(from: Int, idea: String?, automatic: Boolean, cancelled: CompletableFuture<Unit>,
                    current: () -> Boolean, done: (Boolean) -> Unit): Boolean
}

class BookActivity : Activity() {
    private val session = ReaderSession()
    internal fun record(signal: ReaderSignal) {
        (application as? ReaderLibrary)?.diagnostics?.signal(signal)
    }
    private var exiting = false
    private val narration = NarrationSession(setFinished = ::finishSet) { page ->
        if (page == visiblePage && page == reader.index && decide(ReaderInput.AUTOPLAY) == ReaderAction.ADVANCE)
            advance(null, automatic = true)
    }

    private fun finishSet(page: Int) {
        if (page != visiblePage || page != reader.index || decide(ReaderInput.END_SET) != ReaderAction.CONTINUE_PROMPT) return
        // Stay on the final published picture. Showing the button must not
        // visit a draft, change the bookmark or authorize another refill.
        (application as? ReaderLibrary)?.cancelButtonGestures()
        session.invalidate()
        surface.showKeepGoing()
    }
    private var flipForward: Boolean? = null
    private var pendingTurn: TurnSwirl? = null
    private var visiblePage = -1

    private fun cancelTurn() {
        val pending = pendingTurn ?: return
        pendingTurn = null
        record(ReaderSignal.TURN_CANCEL)
        pending.cancel()
        main.removeCallbacks(pending)
        waiting = false
        surface.setWaiting(false)
    }

    internal fun swirlStarted(uptime: Long) {
        pendingTurn?.firstFrame(uptime) { task, deadline -> main.postAtTime(task, deadline) }
    }

    internal fun skipSwirl() {
        pendingTurn?.run()
    }

    internal fun stillWaiting() = waiting

    internal fun interruptReader() {
        record(ReaderSignal.INTERRUPT)
        flipForward = null
        (application as? ReaderLibrary)?.interruptPlayback(this)
        cancelTurn()
        session.invalidate()
        this.session.abandonReset()
        narration.stop()
    }

    internal fun exitToLauncher() {
        val library = application as? ReaderLibrary ?: return
        if (!activeReader()) return
        exiting = true
        policyAttempt++
        surface.interruptEffects()
        if (!library.exitToLauncher(this)) exitFailed()
    }

    internal fun exitFailed() {
        exiting = false
        if (reader.visible && !isFinishing && !isDestroyed) {
            enterPolicy()
            surface.showPaused()
        }
    }

    internal val activeSince get() = session.activeSince
    internal fun activeReader() = !exiting && book is GrowingStory && activeSince >= 0 && hasWindowFocus() && canRead &&
        reader.visible && reader.ready && reader.mode == Mode.PAGE && !isDestroyed && !isFinishing

    // The launcher slider still needs activeReader() to complete its second swipe.
    internal fun acceptsSideButton() = activeReader() && !surface.sliderVisible

    internal fun beginStoryReset() {
        surface.hideKeepGoing()
        flipForward = null
        (application as? ReaderLibrary)?.cancelButtonGestures()
        cancelTurn()
        surface.setWaiting(false)
        narration.stop()
        session.beginReset()
        waiting = true
        surface.setWaiting(true)
    }

    internal fun cancelStoryReset(session: Long) {
        this.session.abandonReset()
        if (isDestroyed || isFinishing) return
        waiting = false
        surface.setWaiting(false)
        if (activeSince == session && activeReader()) surface.showPaused()
    }

    internal fun storyChanged() {
        if (isDestroyed || isFinishing) return
        surface.hideKeepGoing()
        (application as? ReaderLibrary)?.cancelButtonGestures()
        cancelTurn()
        val play = session.changedStory(SystemClock.elapsedRealtime())
        waiting = false
        cancelDecode()
        cache.clear()
        book = null
        narration.stop()
        narration.bind(null)
        if (play && !surface.sliderVisible) narration.visit(autoplay = true)
        inputAt = 0L
        openWhenUnlocked()
    }

    private var waiting = false
    private fun decide(input: ReaderInput): ReaderAction {
        val state = ReaderState(
            active = activeReader(), slider = surface.sliderVisible, waiting = waiting,
            revealing = surface.revealing, cooling = session.cooling(SystemClock.elapsedRealtime()),
            cached = reader.index in cache, visible = reader.index == visiblePage,
            narrating = narration.busy, canPause = narration.canPause,
            pending = when (pendingTurn?.automatic) {
                true -> Pending.AUTOMATIC
                false -> Pending.MANUAL
                null -> Pending.NONE
            }
        )
        val action = ReaderInteractionController.decide(input, state)
        (application as? ReaderLibrary)?.diagnostics?.decision(input, state, action)
        return action
    }

    internal fun canResetStory(): Boolean = when (decide(ReaderInput.RESET)) {
        ReaderAction.CUE -> { waitForNarration(); false }
        ReaderAction.RESET -> true
        else -> false
    }

    internal fun waitForNarration(cue: Boolean = true): Boolean = activeReader() && reader.index in cache &&
        if (cue) narration.hold(SystemClock.uptimeMillis()) { surface.sound?.waitCue() } else narration.busy

    internal fun voiceToken(): Long? =
        if (decide(ReaderInput.SPEAK) == ReaderAction.LISTEN) session.ticket else null

    internal fun voiceCue(text: String?) {
        if (text != null) {
            surface.hideKeepGoing()
            narration.stop()
            surface.sound?.stop()
        }
        surface.voiceCue(text)
    }

    internal fun pendingSideTap(): (() -> Unit)? {
        if (decide(ReaderInput.SIDE_TAP) != ReaderAction.ARM) return null
        val token = session.ticket
        val since = activeSince
        return {
            if (session.current(token) && since == activeSince && acceptsSideButton()) {
                surface.finishOpening()
                pageTap()
            }
        }
    }

    internal fun pageTap(at: Long = SystemClock.uptimeMillis()) {
        val action = if (book is GrowingStory) decide(ReaderInput.TAP) else ReaderAction.ADVANCE
        if (action == ReaderAction.CUE) {
            waitForNarration()
            return
        }
        // Even during cooldown a tap must be able to cancel a live recording.
        val library = application as? ReaderLibrary
        if (library?.consumeVoiceTap(at) { surface.sound?.waitCue() } == true) return
        if (action == ReaderAction.ADVANCE) advance(null)
    }

    internal fun voiceTapFallback(token: Long) {
        if (voiceToken() == token) advance(null)
    }

    internal fun voiceTurn(token: Long, idea: String, transcript: String) {
        if (voiceToken() == token) advance(idea, transcript)
    }

    private fun advance(idea: String?, transcript: String? = null, automatic: Boolean = false) {
        if (exiting || book == null) return
        val source = book as? GrowingStory ?: return act(Event.Tap)
        val now = SystemClock.elapsedRealtime()
        val page = reader.index
        val flip = automatic || (idea == null && source.hasPreview(page))
        (application as? ReaderLibrary)?.cancelButtonGestures()
        val token = session.invalidate()
        val pending = TurnSwirl(automatic) { success ->
            record(if (success) ReaderSignal.TURN_READY else ReaderSignal.TURN_FAILED)
            val active = session.current(token) && book === source && reader.index == page &&
                activeReader() && !surface.sliderVisible
            pendingTurn?.let { main.removeCallbacks(it) }
            pendingTurn = null
            waiting = false
            if (active && success) source.turnTarget(page)?.let { act(Event.Follow(it)) }
            // Keep the outgoing samples through decode so the cloud can settle before the tear.
            if (!active || !success || reader.index == page) surface.setWaiting(false)
            if (active && !success) surface.showPaused()
        }
        record(ReaderSignal.TURN_REQUEST)
        if (source.requestNext(page, idea, automatic, pending.cancelled, { session.current(token) }) { success -> main.post { pending.result(success) } }) {
            surface.hideKeepGoing()
            if (!automatic) session.manualTurn(now)
            pendingTurn = pending
            waiting = true
            narration.stop()
            if (flip) pending.run() else surface.setWaiting(true, transcript)
        } else {
            record(ReaderSignal.TURN_FAILED)
            pending.cancel()
        }
    }

    private lateinit var surface: PageView
    private var book: PageSource? = null
    private var waitingForUnlock = false
    private var policyAttempt = 0L
    private var canRead = !Edition.requiresLock
    private val unlocked = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == Intent.ACTION_USER_UNLOCKED && waitingForUnlock) {
                openWhenUnlocked()
                if (Edition.requiresLock && reader.visible) enterPolicy()
            }
        }
    }
    private lateinit var position: AtomicFile
    private val decode = worker(1)
    private val cache = mutableMapOf<Int, Bitmap>()
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var generation = 0L
    private val decodeToken = Any()
    private var inputAt = 0L
    private var lastClock = SystemClock.elapsedRealtime()
    var reader = Reader()
        private set
    val cachedBytes get() = cache.values.sumOf { it.allocationByteCount }
    val queued get() = decode.queue.size
    internal val displayedDimensions get() = surface.dimensions
    internal var lastDrawNanos = 0L
        private set
    var draws = 0L
        private set

    override fun onCreate(savedInstanceState: Bundle?) = section("Primer.start") {
        super.onCreate(savedInstanceState)
        window.setDecorFitsSystemWindows(false)
        surface = PageView(this, application is ReaderLibrary && savedInstanceState == null)
        if (application is ReaderLibrary && Build.VERSION.SDK_INT >= 31) {
            // The R1 draws an empty dark strip when SystemUI shows transient
            // bars over a locked reader. Use ordinary insets and hide a reveal
            // when it is delivered, including one that never changes focus.
            surface.setOnApplyWindowInsetsListener { view, insets ->
                if (view.hasWindowFocus() && reader.visible && !exiting &&
                    (insets.isVisible(WindowInsets.Type.statusBars()) ||
                        insets.isVisible(WindowInsets.Type.navigationBars()))) {
                    view.windowInsetsController?.hide(WindowInsets.Type.systemBars())
                }
                insets
            }
        }
        if (application is ReaderLibrary && savedInstanceState == null) narration.visit()
        setContentView(surface)
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) {}
        }
        if (!getSystemService(UserManager::class.java).isUserUnlocked) {
            waitingForUnlock = true
            val filter = IntentFilter(Intent.ACTION_USER_UNLOCKED)
            if (Build.VERSION.SDK_INT >= 33) registerReceiver(unlocked, filter, RECEIVER_NOT_EXPORTED)
            else registerReceiver(unlocked, filter)
            reader = reader.reduce(Event.ImportCommitted(0))
        }
        openWhenUnlocked()
    }

    internal fun refreshPictures(narrate: Boolean = true) {
        if (isDestroyed || book == null) return
        // Only initial provisioning replaces a placeholder in place. A racing
        // cold open may have already decoded and presented the real page.
        if (reader.index in cache) return
        if (narrate && activeSince >= 0 && !surface.sliderVisible) narration.visit(autoplay = true) else narration.stop()
        cancelDecode()
        cache.clear()
        book?.let { reader = reader.copy(count = it.pageCount) }
        render()
    }

    private fun openWhenUnlocked() {
        if (!getSystemService(UserManager::class.java).isUserUnlocked) return
        if (waitingForUnlock) {
            unregisterReceiver(unlocked)
            waitingForUnlock = false
        }
        Storage.open {
            val context = applicationContext
            val pointer = AtomicFile(File(context.filesDir, "position"))
            val loaded = try { section("Primer.verify") { Edition.open(context) } }
                catch (e: Exception) { Edition.fault(e); null }
            val start = loaded?.let { Storage.position(pointer, it) } ?: 0
            main.post {
                if (isDestroyed) return@post
                position = pointer
                book = loaded
                visiblePage = -1
                if (loaded is GrowingStory && surface.sound == null) surface.sound = loaded.createSound()
                narration.bind((loaded as? GrowingStory)?.createNarration())
                val growing = loaded is GrowingStory
                val count = loaded?.pageCount ?: 0
                val index = if (growing) start.coerceAtMost(maxOf(0, count - 1)) else start
                reader = reader.copy(growing = growing).reduce(Event.ImportCommitted(count, index))
                render()
            }
        }
    }

    // API 30–32 fallback only. API 33+ registers the platform invoked callback above.
    @android.annotation.SuppressLint("GestureBackNavigation")
    @Suppress("DEPRECATION", "OVERRIDE_DEPRECATION")
    override fun onBackPressed() = Unit

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        session.focus(if (hasFocus && reader.visible) SystemClock.uptimeMillis() else -1L)
        if (hasFocus) record(ReaderSignal.FOCUS)
        if (hasFocus) window.insetsController?.apply {
            systemBarsBehavior = if (application is ReaderLibrary && Build.VERSION.SDK_INT >= 31)
                WindowInsetsController.BEHAVIOR_DEFAULT
            else WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            hide(WindowInsets.Type.systemBars())
        } else {
            interruptReader()
            surface.cancel()
        }
        if (hasFocus && Edition.requiresLock && reader.visible) enterPolicy()
    }

    override fun onResume() {
        super.onResume()
        reader = reader.reduce(Event.Resume)
        if (hasWindowFocus()) session.focus(SystemClock.uptimeMillis())
        enterPolicy()
    }

    private fun enterPolicy() {
        if (exiting) return
        val attempt = ++policyAttempt
        Edition.enter(this) { verified ->
            if (attempt == policyAttempt && reader.visible && !isDestroyed) {
                if (canRead && !verified) interruptReader()
                canRead = verified
                render()
            }
        }
    }

    override fun onPause() {
        section("Primer.pause") {
            session.focus(-1L)
            policyAttempt++
            session.invalidate()
            surface.interruptEffects()
            surface.cancel()
            if (Edition.requiresLock) {
                canRead = false
                surface.show(null, Mode.FALLBACK)
            }
            reader = reader.reduce(Event.SleepRequested)
            cancelDecode()
        }
        super.onPause()
    }

    override fun onDestroy() {
        cancelTurn()
        narration.bind(null)
        surface.sound?.release()
        surface.sound = null
        if (waitingForUnlock) unregisterReceiver(unlocked)
        cancelDecode()
        decode.shutdownNow()
        cache.clear()
        super.onDestroy()
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (surface.revealing) {
            surface.finishReveal()
            pageSettled()
        }
        reader = reader.reduce(Event.MemoryTrim)
        cancelDecode()
        cache.keys.retainAll(setOf(reader.index))
        if (reader.visible && !reader.ready) render(prefetch = false)
    }

    private fun cancelDecode() {
        generation++
        decode.queue.clear()
        main.removeCallbacksAndMessages(decodeToken)
    }

    override fun onKeyUp(keyCode: Int, event: KeyEvent): Boolean {
        val action = Edition.key(keyCode) ?: return super.onKeyUp(keyCode, event)
        (application as? ReaderLibrary)?.cancelButtonGestures()
        if (surface.dismissSlider()) return true
        if (!event.isCanceled) act(action)
        return true
    }

    internal fun act(event: Event) = section("Primer.input") {
        if (!canRead || book == null) return@section
        val source = book as? GrowingStory
        val wheel = source != null && (event == Event.WheelNext || event == Event.WheelPrevious)
        val action = if (wheel) decide(if (event == Event.WheelNext) ReaderInput.FORWARD else ReaderInput.BACKWARD) else null
        if (action == ReaderAction.CANCEL_AUTO) {
            cancelTurn()
            session.invalidate()
            surface.showPaused()
            return@section
        }
        if (action == ReaderAction.IGNORE) return@section
        surface.finishOpening()
        val navigation = if (source != null && wheel) {
            when (action) {
                ReaderAction.PAUSE -> { narration.pauseAfterPage(); surface.showPaused(); return@section }
                ReaderAction.CUE -> { waitForNarration(); return@section }
                ReaderAction.BROWSE -> Unit
                else -> return@section
            }
            val target = source.neighbor(reader.index, event == Event.WheelNext) ?: return@section
            Event.Follow(target)
        } else event
        if (source != null && navigation is Event.Follow && reader.count < source.pageCount) {
            reader = reader.copy(count = source.pageCount)
        }
        val now = SystemClock.elapsedRealtime()
        val before = reader.index
        reader = reader.reduce(Event.ClockAdvance(now - lastClock)).reduce(navigation)
        lastClock = now
        if (reader.index != before) {
            surface.hideKeepGoing()
            (application as? ReaderLibrary)?.cancelButtonGestures()
            cancelTurn()
            if (event == Event.WheelNext || event == Event.WheelPrevious) surface.setWaiting(false)
            visiblePage = -1
            flipForward = if (source != null && !waiting) event != Event.WheelPrevious else null
            if (source != null && !waiting && hasWindowFocus() && !surface.sliderVisible) {
                narration.visit(autoplay = event is Event.Follow)
            } else narration.stop()
            session.invalidate()
            inputAt = SystemClock.elapsedRealtimeNanos()
            Edition.trace("accepted ns=$inputAt page=${reader.index}")
            render()
        }
    }

    private fun render(prefetch: Boolean = true) {
        cancelDecode()
        if (!reader.visible) return
        if (!canRead) {
            surface.show(null, Mode.FALLBACK)
            return
        }
        val index = reader.index
        val ticket = generation
        val current = book
        if (reader.mode != Mode.PAGE || current == null) {
            surface.show(null, reader.mode)
            return
        }
        val adjacent = if (current is GrowingStory) {
            listOfNotNull(index, current.neighbor(index, true), current.neighbor(index, false))
        } else listOf(index, index + 1, index - 1)
        cache.keys.retainAll(adjacent.toSet())
        cache[index]?.let { present(index, it) }
        val order = if (prefetch) adjacent else listOf(index)
        val missing = order.filter { it in 0 until current.pageCount && it !in cache }
        if (missing.isEmpty()) return
        val enqueued = SystemClock.elapsedRealtimeNanos()
        decode.execute {
            for (page in missing) {
                if (ticket != generation) break
                val start = SystemClock.elapsedRealtimeNanos()
                if (page == index) (current as? GrowingStory)?.markFrame(page, "decode")
                // Slot zero can be a placeholder until provisioning finishes.
                val placeholder = current is GrowingStory && !current.hasIllustration(page)
                val result = try { section("Primer.decode") { bitmap(current.page(page)) } }
                    catch (e: Exception) { Edition.fault(e); null }
                Edition.trace("decode page=$page queued=$enqueued start=$start end=${SystemClock.elapsedRealtimeNanos()}")
                main.postAtTime({
                    if (ticket != generation || isDestroyed) return@postAtTime
                    if (result != null) {
                        if (!placeholder) cache[page] = result
                        if (page == index) present(index, result, placeholder)
                    } else if (page == index) {
                        cancelDecode()
                        cache.clear()
                        narration.stop()
                        reader = reader.reduce(Event.DecodeFailed(index))
                        surface.show(null, Mode.FALLBACK)
                    }
                }, decodeToken, SystemClock.uptimeMillis())
            }
        }
    }

    private fun present(index: Int, image: Bitmap, placeholder: Boolean = false) {
        reader = reader.reduce(Event.DecodeSucceeded(index))
        val direction = flipForward
        flipForward = null
        if (direction != null && !placeholder && surface.showFlip(image, direction)) return
        if (surface.revealing) return
        surface.show(image, Mode.PAGE, animateArrival = !placeholder && book is GrowingStory && !waiting)
        if (!surface.revealing) pageSettled()
    }

    /** Arm speech and commit timing only for the first unobscured illustration. */
    internal fun pageSettled() {
        val index = reader.index
        if (!reader.ready || reader.mode != Mode.PAGE || index !in cache) return
        val source = book as? GrowingStory
        if (source?.markFrame(index, "present") == true && surface.isHardwareAccelerated) {
            val ticket = generation
            surface.viewTreeObserver.registerFrameCommitCallback {
                if (generation == ticket && reader.index == index) source.markFrame(index, "commit")
            }
        }
        if (source != null) narration.present(index, source.isSetEnd(index))
    }

    internal fun drawn() {
        if (!canRead) return
        if (reader.mode == Mode.PAGE && !reader.ready) return
        if (inputAt != 0L && (reader.mode == Mode.END || reader.mode == Mode.PAGE)) {
            Storage.save(position, checkNotNull(book), reader.index)
        }
        if (reader.mode == Mode.PAGE) (book as? GrowingStory)?.markFrame(reader.index, "drawn")
        if (activeReader() && !surface.sliderVisible) {
            narration.drawn(reader.index)
            // Placeholder bitmaps never enter the cache. The cover and cloud skip drawn().
            if (!waiting && reader.index != visiblePage && reader.index in cache) {
                record(ReaderSignal.VISIBLE)
                visiblePage = reader.index
                (book as? GrowingStory)?.pageVisible(visiblePage)
            }
        }
        lastDrawNanos = SystemClock.elapsedRealtimeNanos()
        draws++
        Edition.trace("draw mode=${reader.mode} page=${reader.index} count=${reader.count} bytes=$cachedBytes queue=$queued ns=$lastDrawNanos input=$inputAt")
        inputAt = 0
    }
}
