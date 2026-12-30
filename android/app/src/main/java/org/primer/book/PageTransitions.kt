package org.primer.book

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ValueAnimator
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.os.Build
import android.os.SystemClock
import android.view.View
import android.view.animation.LinearInterpolator
import primer.Mode
import primer.Pointer

/** Main-thread owner of the displayed page, outgoing sheet and animation callbacks.
 * TurnSwirl gates the request independently: it can outlive the visual wait budget.
 */
internal class PageTransitions(
    private val view: PageView,
    private val host: BookActivity,
    private val pointer: Pointer,
    coldStart: Boolean
) {
    private enum class Phase(val signal: ReaderSignal) {
        OPENING(ReaderSignal.OPENING), SWIRL(ReaderSignal.SWIRL), SETTLE(ReaderSignal.SETTLE),
        TEAR(ReaderSignal.TEAR), IDLE(ReaderSignal.IDLE)
    }

    private var phase = Phase.IDLE
    private var opening = if (coldStart) BookOpening(
        BitmapFactory.decodeResource(view.resources, R.drawable.primer_cover)
    ) else null
    private var cloud: PixelCloud? = null
    private var cloudPending = false
    private var cloudStarted = 0L
    private var cloudDeadline = 0L
    private var settleAt = 0L
    private var framePending = false
    private val flip = FlipSession<ValueAnimator>(host::pageSettled)
    private val paper by lazy { NotePageRenderer() }
    private var previous: Bitmap? = null
    private var forward = true
    private var prepareOnce = true
    private var prepareOnDraw = false

    var image: Bitmap? = null
        private set
    var mode = Mode.BOOT
        private set
    val waiting get() = phase == Phase.SWIRL || phase == Phase.SETTLE
    val flipping get() = phase == Phase.TEAR
    val revealing get() = phase == Phase.SETTLE || flipping

    init {
        if (coldStart) enter(Phase.OPENING)
    }

    private fun enter(next: Phase) {
        if (phase == next) return
        phase = next
        host.record(next.signal)
    }

    fun visiblePage() = mode == Mode.PAGE && image != null && view.isShown &&
        view.windowVisibility == View.VISIBLE && view.hasWindowFocus()

    fun finishOpening() {
        if (phase != Phase.OPENING || image == null) return
        opening = null
        enter(Phase.IDLE)
        view.invalidate()
    }

    fun drawOpening(canvas: Canvas, page: Bitmap?): Boolean {
        val cover = opening ?: return false
        if ((page == null || ValueAnimator.areAnimatorsEnabled()) && cover.draw(canvas, page, view.drawingTime)) {
            if (page != null) view.postInvalidateOnAnimation()
            return true
        }
        opening = null
        enter(Phase.IDLE)
        return false
    }

    fun show(bitmap: Bitmap?, next: Mode, animateArrival: Boolean) {
        cancelFlip()
        if (bitmap !== image || next != mode) {
            view.hideKeepGoing()
            if (!animateArrival || bitmap == null || next != Mode.PAGE || !returnCloud(bitmap)) clearEffects()
        }
        image = bitmap
        mode = next
        view.invalidate()
    }

    /** The incoming page is current even if interrupted while reassembling the outgoing sheet. */
    fun showFlip(next: Bitmap, forward: Boolean): Boolean {
        cancelFlip()
        val old = image ?: return false
        if (old === next || old.isRecycled || next.isRecycled || revealing ||
            !visiblePage() || view.width <= 0 || view.height <= 0 || !ValueAnimator.areAnimatorsEnabled()) return false
        finishOpening()
        val returning = returnCloud(old)
        if (!returning) clearEffects()
        pointer.cancel()
        previous = old
        image = next
        this.forward = forward
        if (!returning) startFlip()
        return true
    }

    fun setWaiting(waiting: Boolean, transcript: String?) {
        if (!waiting) {
            if (this.waiting) endCloud()
            return
        }
        cancelFlip()
        finishOpening()
        if (this.waiting) return
        if (!visiblePage()) {
            host.interruptReader()
            return
        }
        enter(Phase.SWIRL)
        view.waitingCaption(true, transcript)
        view.invalidate()
        view.sound?.start()
        cloudDeadline = SystemClock.uptimeMillis() + WAIT_MS
        view.postDelayed(stopCloud, WAIT_MS)
        if (ValueAnimator.areAnimatorsEnabled()) {
            val effect = cloud ?: PixelCloud().also { cloud = it }
            effect.sample(checkNotNull(image))
            cloudPending = true
        } else host.skipSwirl()
    }

    /** Start the minimum display interval on the first drawable frame. */
    fun beginFrame(): Boolean {
        if (cloudPending) {
            cloudPending = false
            when {
                !visiblePage() -> view.interruptEffects()
                !ValueAnimator.areAnimatorsEnabled() -> view.post(stopCloud)
                else -> {
                    cloudStarted = SystemClock.uptimeMillis()
                    host.swirlStarted(cloudStarted)
                }
            }
        }
        return cloudStarted != 0L
    }

    private fun returnCloud(page: Bitmap): Boolean {
        val now = SystemClock.uptimeMillis()
        if (phase != Phase.SWIRL || cloudStarted == 0L || now - cloudStarted < 430L ||
            now + PixelCloud.RETURN_MS > cloudDeadline || !visiblePage() ||
            !ValueAnimator.areAnimatorsEnabled()) return false
        checkNotNull(cloud).arrive(page, now - cloudStarted)
        settleAt = now + PixelCloud.RETURN_MS
        enter(Phase.SETTLE)
        pointer.cancel()
        view.sound?.fadeOut()
        view.removeCallbacks(nextFrame)
        framePending = false
        view.invalidate()
        return true
    }

    private val stopCloud = Runnable {
        if (!waiting) return@Runnable
        val settled = phase == Phase.SETTLE
        val tear = settled && previous != null && visiblePage() && ValueAnimator.areAnimatorsEnabled()
        endCloud(tear)
        if (!settled) host.skipSwirl()
        else if (!tear) host.pageSettled()
    }

    private val nextFrame = Runnable {
        framePending = false
        if (waiting) {
            val now = SystemClock.uptimeMillis()
            if (!ValueAnimator.areAnimatorsEnabled() || now >= cloudDeadline ||
                (phase == Phase.SETTLE && now >= settleAt)) stopCloud.run()
            else view.invalidate()
        }
    }

    private fun endCloud(tear: Boolean = false) {
        view.waitingCaption(false, null)
        view.invalidate()
        if (phase == Phase.SWIRL) view.sound?.fadeOut()
        cloudPending = false
        view.removeCallbacks(nextFrame)
        view.removeCallbacks(stopCloud)
        framePending = false
        cloudStarted = 0L
        if (tear) startFlip() else {
            previous = null
            enter(Phase.IDLE)
        }
    }

    private fun startFlip() {
        prepareOnce = false
        cancelPreparation()
        val turn = ValueAnimator.ofFloat(0f, 1f)
        flip.start(turn)
        enter(Phase.TEAR)
        turn.duration = 980L
        // NotePage models acceleration as the binding lets go.
        turn.interpolator = LinearInterpolator()
        turn.addUpdateListener { view.invalidate() }
        turn.addListener(object : AnimatorListenerAdapter() {
            override fun onAnimationEnd(animation: Animator) {
                if (flip.active !== animation) return
                paper.release()
                previous = null
                enter(Phase.IDLE)
                view.invalidate()
                if (visiblePage()) flip.finish(turn) else flip.cancel()
            }
        })
        turn.start()
    }

    fun finishReveal() {
        cancelFlip()
        if (phase == Phase.SETTLE) endCloud()
    }

    private fun cancelFlip() {
        previous = null
        val turn = flip.active ?: return
        paper.release()
        flip.cancel()
        turn.removeAllUpdateListeners()
        turn.removeAllListeners()
        turn.cancel()
        enter(Phase.IDLE)
        view.invalidate()
    }

    private fun clearEffects() {
        cancelPreparation()
        cancelFlip()
        if (waiting) endCloud()
        view.hidePause()
    }

    fun interrupt() {
        finishOpening()
        view.sound?.stop()
        clearEffects()
    }

    fun detach() {
        opening = null
        cloud = null
        enter(Phase.IDLE)
    }

    fun drawPage(canvas: Canvas, page: Bitmap, bounds: RectF, brush: Paint) {
        if (cloudStarted != 0L) {
            val now = SystemClock.uptimeMillis()
            checkNotNull(cloud).draw(canvas, previous ?: page, bounds, now - cloudStarted, cloudDeadline - now)
            if (!framePending) {
                framePending = true
                // Full refresh only for the brief return. Throttle the open-ended wait.
                if (phase == Phase.SETTLE) view.postOnAnimation(nextFrame)
                else view.postOnAnimationDelayed(nextFrame, 30L)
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
    }

    private fun narratedStill() = phase == Phase.IDLE && !view.sliderVisible && visiblePage() &&
        ValueAnimator.areAnimatorsEnabled() && host.waitForNarration(cue = false)

    private val preparePaper = Runnable {
        if (narratedStill()) {
            prepareOnDraw = true
            view.invalidate()
        }
    }

    private fun cancelPreparation() {
        view.removeCallbacks(preparePaper)
        prepareOnDraw = false
    }

    fun afterDraw(canvas: Canvas) {
        // Warm up the curl with one identical frame after narration starts.
        if (prepareOnce && Build.VERSION.SDK_INT >= 33 && canvas.isHardwareAccelerated && narratedStill()) {
            prepareOnce = false
            view.postDelayed(preparePaper, 300L)
        }
    }

    private companion object {
        const val WAIT_MS = 24_500L
    }
}
