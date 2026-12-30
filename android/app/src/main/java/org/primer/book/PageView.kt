package org.primer.book

import android.graphics.*
import android.os.SystemClock
import android.os.Trace
import android.view.*
import primer.Mode
import primer.Pointer
import kotlin.math.*

internal interface GenerationSound {
    fun waitCue()
    fun start()
    fun fadeOut()
    fun stop()
    fun release()
}

internal class PageView(private val host: BookActivity, coldStart: Boolean) : View(host) {
    var sound: GenerationSound? = null
    private val pointer = Pointer()
    private val keepGoing by lazy { KeepGoingView(resources) }
    private var promptSince = -1L
    internal val awaitingContinuation get() = promptSince >= 0L

    override fun getAccessibilityClassName(): CharSequence =
        if (awaitingContinuation) KeepGoingView.ROLE else super.getAccessibilityClassName()

    override fun drawableStateChanged() {
        super.drawableStateChanged()
        if (awaitingContinuation) invalidate()
    }

    fun showKeepGoing() {
        // A finger already down during narration cannot accept this prompt.
        pointer.cancel()
        promptSince = SystemClock.uptimeMillis()
        isClickable = true
        contentDescription = KeepGoingView.LABEL
        invalidate()
    }

    fun hideKeepGoing() {
        if (!awaitingContinuation) return
        pointer.cancel()
        isPressed = false
        promptSince = -1L
        isClickable = false
        contentDescription = null
        invalidate()
    }

    private val slider = if (host.application is ReaderLibrary) ExitSlider(this) else null
    fun dismissSlider() = slider?.cancel() == true
    val sliderVisible get() = slider?.visible == true
    private val slop = ViewConfiguration.get(host).scaledTouchSlop.toFloat() * 2
    private val brush = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val bounds = RectF()
    private val gold = 0xffffdfa0.toInt()
    private val drawingLabel = StoryLabel(resources, "Still drawing…", 27f, 225f, 0xfffff3d6.toInt(), weight = 525f)
    private val pausedLabel = StoryLabel(resources, "Paused", 30f, 120f, 0xfffff3d6.toInt(), weight = 525f)
    private val endLabel = StoryLabel(resources, "The end", 34f, 320f, gold, italic = true)
    private var x0 = 0f
    private var y0 = 0f
    private val transitions = PageTransitions(this, host, pointer, coldStart)
    internal val dimensions get() = transitions.image?.let { it.width to it.height }
    val flipping get() = transitions.flipping
    val revealing get() = transitions.revealing
    fun finishOpening() = transitions.finishOpening()
    fun finishReveal() = transitions.finishReveal()
    fun setWaiting(waiting: Boolean, transcript: String? = null) = transitions.setWaiting(waiting, transcript)
    fun showFlip(next: Bitmap, forward: Boolean = true) = transitions.showFlip(next, forward)
    fun show(bitmap: Bitmap?, next: Mode, animateArrival: Boolean = false) =
        transitions.show(bitmap, next, animateArrival)

    private var paused = false
    private val clearPause = Runnable { paused = false; invalidate() }
    private val speech = VoiceCaption { text ->
        StoryLabel(resources, text, 27f, 338f, 0xfffff3d6.toInt(), weight = 540f)
    }
    fun voiceCue(text: String?) {
        paused = false
        speech.cue(text)
        invalidate()
    }
    fun showPaused() {
        removeCallbacks(clearPause)
        paused = true
        invalidate()
        postDelayed(clearPause, 1500L)
    }
    internal fun waitingCaption(waiting: Boolean, transcript: String?) {
        speech.setWaiting(waiting, transcript)
        if (waiting) paused = false
    }

    internal fun hidePause() {
        removeCallbacks(clearPause)
        if (paused) clearPause.run()
    }

    fun interruptEffects() {
        host.interruptReader()
        dismissSlider()
        transitions.interrupt()
    }

    override fun onWindowFocusChanged(hasWindowFocus: Boolean) {
        super.onWindowFocusChanged(hasWindowFocus)
        if (!hasWindowFocus) interruptEffects()
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (!isVisible) interruptEffects()
    }

    override fun onDetachedFromWindow() {
        interruptEffects()
        transitions.detach()
        super.onDetachedFromWindow()
    }

    fun cancel() {
        pointer.cancel()
        isPressed = false
        dismissSlider()
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val obscured = event.flags and (MotionEvent.FLAG_WINDOW_IS_OBSCURED or MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED) != 0
        if (slider != null && transitions.visiblePage()) {
            if (slider.touch(event, obscured, host::exitToLauncher)) {
                hideKeepGoing()
                host.interruptReader()
                pointer.cancel()
                return true
            }
        } else dismissSlider()
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                finishOpening()
                x0 = event.x
                y0 = event.y
                pointer.down(event.getPointerId(0))
                if (obscured || revealing || event.downTime < promptSince) pointer.reject()
                else if (awaitingContinuation) isPressed = true
            }
            MotionEvent.ACTION_POINTER_DOWN, MotionEvent.ACTION_POINTER_UP -> {
                isPressed = false
                pointer.reject()
            }
            MotionEvent.ACTION_CANCEL -> cancel()
            MotionEvent.ACTION_MOVE, MotionEvent.ACTION_UP -> {
                if (event.pointerCount != 1 || hypot(event.x - x0, event.y - y0) > slop || obscured
                ) {
                    isPressed = false
                    pointer.reject()
                }
                if (event.actionMasked == MotionEvent.ACTION_UP) isPressed = false
                if (event.actionMasked == MotionEvent.ACTION_UP && pointer.up(event.getPointerId(0))) {
                    // Binder delivery of the key release and UI processing can arrive
                    // in either order. Use the actual touch time to compare the two.
                    touchUpAt = event.eventTime
                    try { performClick() } finally { touchUpAt = null }
                }
            }
        }
        return true
    }

    private var touchUpAt: Long? = null

    override fun performClick(): Boolean {
        super.performClick()
        host.pageTap(touchUpAt ?: SystemClock.uptimeMillis())
        return true
    }

    override fun onDraw(canvas: Canvas) {
        if (awaitingContinuation) {
            // A static button, not a story visit. Do not republish the page,
            // arm audio or run the lookahead gate on a redraw.
            keepGoing.draw(canvas, width, height, isPressed)
            return
        }
        val animating = transitions.beginFrame()
        if (!animating) Trace.beginSection("Primer.draw")
        try {
            val scale = max(width / 480f, height / 640f)
            canvas.save()
            canvas.translate((width - scale * 480) / 2, (height - scale * 640) / 2)
            canvas.scale(scale, scale)
            val page = transitions.image
            if (transitions.drawOpening(canvas, page)) {
                canvas.restore()
                return
            }
            if (page != null) {
                bounds.set(0f, 0f, 480f, 640f)
                transitions.drawPage(canvas, page, bounds, brush)
                if (!flipping && !transitions.waiting && !paused && host.stillWaiting() && !sliderVisible) {
                    // The animation and sound have a power budget. The request may still
                    // be live. Keep a static cue so the old page doesn't look tappable.
                    brush.color = 0xf2172941.toInt()
                    canvas.drawRoundRect(100f, 518f, 380f, 579f, 30f, 30f, brush)
                    drawingLabel.draw(canvas, 240f, 549f)
                }
                if (paused) {
                    brush.color = 0xff132540.toInt()
                    canvas.drawRoundRect(164f, 520f, 316f, 578f, 29f, 29f, brush)
                    pausedLabel.draw(canvas, 240f, 549f)
                }
                val lines = speech.lines
                if (lines.isNotEmpty() && !sliderVisible) {
                    val extra = (lines.size - 1) * 34f
                    brush.color = 0xf2172941.toInt()
                    canvas.drawRoundRect(30f, 518f - extra, 450f, 591f, 36f, 36f, brush)
                    brush.color = gold
                    canvas.drawCircle(65f, 555f - extra / 2f, 9f, brush)
                    for (i in lines.indices) lines[i].draw(canvas, 258f, 555f - extra + i * 34f)
                }
            } else {
                canvas.drawColor(0xff182642.toInt())
                if (transitions.mode == Mode.END) night(canvas)
                if (transitions.mode == Mode.FALLBACK) {
                    brush.color = 0xff849cb4.toInt()
                    canvas.drawCircle(240f, 320f, 21f, brush)
                }
            }
            canvas.restore()
            slider?.draw(canvas)
            if (!animating && !flipping) {
                host.drawn()
                transitions.afterDraw(canvas)
            }
        } finally { if (!animating) Trace.endSection() }
    }

    private fun night(c: Canvas) {
        fun disc(x: Float, y: Float, r: Float, color: Int) {
            brush.color = color
            c.drawCircle(x, y, r, brush)
        }
        for (i in 1..29) disc((i * 137 % 480).toFloat(), (i * i * 17 % 353 + 12).toFloat(), (i % 3 + 1).toFloat(), gold)
        disc(240f, 226f, 79f, gold)
        disc(275f, 194f, 72f, 0xff182642.toInt())
        disc(355f, 888f, 498f, 0xff315a67.toInt())
        disc(32f, 930f, 482f, 0xff244654.toInt())
        disc(385f, 1100f, 570f, 0xff112e40.toInt())
        endLabel.draw(c, 240f, 455f)
    }
}
