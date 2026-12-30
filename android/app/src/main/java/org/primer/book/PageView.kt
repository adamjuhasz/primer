package org.primer.book

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ValueAnimator
import android.graphics.*
import android.os.Build
import android.os.SystemClock
import android.os.Trace
import android.view.*
import android.view.animation.LinearInterpolator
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
    private var opening = if (coldStart) BookOpening(
        BitmapFactory.decodeResource(resources, R.drawable.primer_cover)
    ) else null

    fun finishOpening() {
        if (opening == null || image == null) return
        opening = null
        invalidate()
    }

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
    internal val dimensions get() = image?.let { it.width to it.height }
    private var image: Bitmap? = null
    private var mode = Mode.BOOT
    private var waiting = false
    private var cloud: PixelCloud? = null
    private var cloudStarted = 0L
    private var cloudDeadline = 0L
    private var settleAt = 0L
    private val flip = FlipSession<ValueAnimator>(host::pageSettled)
    private val paper by lazy { NotePageRenderer() }
    private var prepareOnce = true
    private var prepareOnDraw = false
    private fun narratedStill() = !waiting && !revealing && !sliderVisible && visiblePage() &&
        ValueAnimator.areAnimatorsEnabled() && host.waitForNarration(cue = false)
    private val preparePaper = Runnable {
        if (narratedStill()) {
            prepareOnDraw = true
            invalidate()
        }
    }
    private var previous: Bitmap? = null
    private var forward = true
    val flipping get() = flip.active != null
    val revealing get() = settleAt != 0L || flipping
    private var framePending = false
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
    private var cloudPending = false
    private val stopCloud = Runnable {
        val settled = settleAt != 0L
        setWaiting(false)
        when {
            !settled -> host.skipSwirl()
            previous != null && visiblePage() && ValueAnimator.areAnimatorsEnabled() -> startFlip()
            else -> {
                previous = null
                host.pageSettled()
            }
        }
    }
    private val nextFrame = Runnable {
        framePending = false
        if (waiting) {
            val now = SystemClock.uptimeMillis()
            if (!ValueAnimator.areAnimatorsEnabled() || now >= cloudDeadline ||
                (settleAt != 0L && now >= settleAt)) stopCloud.run()
            else invalidate()
        }
    }

    private fun visiblePage() = mode == Mode.PAGE && image != null && isShown &&
        windowVisibility == VISIBLE && hasWindowFocus()

    fun setWaiting(waiting: Boolean, transcript: String? = null) {
        if (waiting) {
            cancelFlip()
            finishOpening()
        }
        if (waiting == this.waiting) return
        if (waiting && !visiblePage()) {
            host.interruptReader()
            return
        }
        this.waiting = waiting
        speech.setWaiting(waiting, transcript)
        invalidate()
        if (waiting) {
            sound?.start()
            paused = false
            cloudDeadline = SystemClock.uptimeMillis() + 24_500L
            postDelayed(stopCloud, 24_500L)
            if (ValueAnimator.areAnimatorsEnabled()) {
                val effect = cloud ?: PixelCloud().also { cloud = it }
                effect.sample(checkNotNull(image))
                cloudPending = true
            } else host.skipSwirl()
        } else {
            if (settleAt == 0L) sound?.fadeOut()
            settleAt = 0L
            cloudPending = false
            removeCallbacks(nextFrame)
            removeCallbacks(stopCloud)
            framePending = false
            cloudStarted = 0L
        }
    }

    private fun clearEffects() {
        removeCallbacks(preparePaper)
        prepareOnDraw = false
        cancelFlip()
        setWaiting(false)
        removeCallbacks(clearPause)
        if (paused) clearPause.run()
    }

    fun interruptEffects() {
        host.interruptReader()
        dismissSlider()
        finishOpening()
        sound?.stop()
        clearEffects()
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
        opening = null
        cloud = null
        super.onDetachedFromWindow()
    }

    /** The incoming page becomes current immediately. Only the turn retains the outgoing bitmap. */
    fun showFlip(next: Bitmap, forward: Boolean = true): Boolean {
        cancelFlip()
        val old = image ?: return false
        if (old === next || old.isRecycled || next.isRecycled || revealing ||
            !visiblePage() || width <= 0 || height <= 0 || !ValueAnimator.areAnimatorsEnabled()) return false
        finishOpening()
        // A slow, directed turn still has a cloud on screen. Reassemble the
        // original picture before peeling it away, keeping the new page underneath.
        val returning = returnCloud(old)
        if (!returning) clearEffects()
        pointer.cancel()
        previous = old
        image = next
        mode = Mode.PAGE
        this.forward = forward
        if (!returning) startFlip()
        return true
    }

    private fun startFlip() {
        prepareOnce = false
        removeCallbacks(preparePaper)
        prepareOnDraw = false
        val turn = ValueAnimator.ofFloat(0f, 1f)
        flip.start(turn)
        turn.duration = 980L
        // NotePage models elapsed time, including acceleration as the binding lets go.
        turn.interpolator = LinearInterpolator()
        turn.addUpdateListener { invalidate() }
        turn.addListener(object : AnimatorListenerAdapter() {
            override fun onAnimationEnd(animation: Animator) {
                if (flip.active !== animation) return
                paper.release()
                previous = null
                invalidate()
                if (visiblePage()) flip.finish(turn) else flip.cancel()
            }
        })
        turn.start()
    }

    fun finishReveal() {
        cancelFlip()
        if (settleAt != 0L) setWaiting(false)
    }

    private fun cancelFlip() {
        previous = null
        val turn = flip.active ?: return
        paper.release()
        flip.cancel()
        turn.removeAllUpdateListeners()
        turn.removeAllListeners()
        turn.cancel()
        invalidate()
    }

    private fun returnCloud(page: Bitmap): Boolean {
        val now = SystemClock.uptimeMillis()
        if (!waiting || revealing || cloudStarted == 0L || now - cloudStarted < 430L ||
            now + PixelCloud.RETURN_MS > cloudDeadline || !visiblePage() ||
            !ValueAnimator.areAnimatorsEnabled()) return false
        checkNotNull(cloud).arrive(page, now - cloudStarted)
        settleAt = now + PixelCloud.RETURN_MS
        pointer.cancel()
        sound?.fadeOut()
        removeCallbacks(nextFrame)
        framePending = false
        invalidate()
        return true
    }

    fun show(bitmap: Bitmap?, next: Mode, animateArrival: Boolean = false) {
        cancelFlip()
        if (bitmap !== image || next != mode) {
            hideKeepGoing()
            if (!animateArrival || bitmap == null || next != Mode.PAGE || !returnCloud(bitmap)) clearEffects()
        }
        image = bitmap
        mode = next
        invalidate()
    }

    fun cancel() {
        pointer.cancel()
        isPressed = false
        dismissSlider()
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val obscured = event.flags and (MotionEvent.FLAG_WINDOW_IS_OBSCURED or MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED) != 0
        if (slider != null && visiblePage()) {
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
        if (cloudPending) {
            cloudPending = false
            when {
                !visiblePage() -> interruptEffects()
                !ValueAnimator.areAnimatorsEnabled() -> post(stopCloud)
                else -> {
                    cloudStarted = SystemClock.uptimeMillis()
                    host.swirlStarted(cloudStarted)
                }
            }
        }
        val animating = cloudStarted != 0L
        if (!animating) Trace.beginSection("Primer.draw")
        try {
            val scale = max(width / 480f, height / 640f)
            canvas.save()
            canvas.translate((width - scale * 480) / 2, (height - scale * 640) / 2)
            canvas.scale(scale, scale)
            val page = image
            val cover = opening
            if (cover != null) {
                if ((page == null || ValueAnimator.areAnimatorsEnabled()) &&
                    cover.draw(canvas, page, drawingTime)) {
                    canvas.restore()
                    if (page != null) postInvalidateOnAnimation()
                    return
                }
                opening = null
            }
            if (page != null) {
                bounds.set(0f, 0f, 480f, 640f)
                if (animating) {
                    val now = SystemClock.uptimeMillis()
                    cloud?.draw(canvas, previous ?: page, bounds, now - cloudStarted, cloudDeadline - now)
                    if (!framePending) {
                        framePending = true
                        // Full refresh only for the brief return. Throttle the open-ended wait.
                        if (revealing) postOnAnimation(nextFrame) else postOnAnimationDelayed(nextFrame, 30L)
                    }
                } else if (flipping) {
                    val old = checkNotNull(previous)
                    val progress = checkNotNull(flip.active).animatedFraction
                    if (forward) paper.draw(canvas, old, page, bounds, progress)
                    else paper.draw(canvas, page, old, bounds, 1f - progress)
                } else if (prepareOnDraw && narratedStill()) {
                    paper.drawFlat(canvas, page, bounds)
                } else {
                    canvas.drawBitmap(page, null, bounds, brush)
                }
                prepareOnDraw = false
                if (!flipping && !waiting && !paused && host.stillWaiting() && !sliderVisible) {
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
                if (mode == Mode.END) night(canvas)
                if (mode == Mode.FALLBACK) {
                    brush.color = 0xff849cb4.toInt()
                    canvas.drawCircle(240f, 320f, 21f, brush)
                }
            }
            canvas.restore()
            slider?.draw(canvas)
            if (!animating && !flipping) {
                host.drawn()
                // First let the real page and narration start. One identical
                // frame during narration keeps compilation out of the curl.
                if (prepareOnce && Build.VERSION.SDK_INT >= 33 && canvas.isHardwareAccelerated && narratedStill()) {
                    prepareOnce = false
                    postDelayed(preparePaper, 300L)
                }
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
