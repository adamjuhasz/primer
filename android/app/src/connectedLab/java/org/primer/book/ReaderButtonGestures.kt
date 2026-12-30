package org.primer.book

import primer.ButtonEvent
import primer.ButtonGestureDetector

/** Reader bindings. The detector knows nothing about pages, payment or the microphone. */
internal class ReaderButtonGestures(
    scheduler: ButtonGestureDetector.Scheduler,
    private val preparePage: (ButtonEvent) -> (() -> Unit)?,
    private val newStory: (ButtonEvent) -> Unit,
    private val voice: (phase: String, anchor: Long, event: ButtonEvent) -> Unit,
    private val cancelSpeech: () -> Unit,
    private val protocol: () -> PrimerLink.Protocol
) : ButtonGestureDetector.SimpleOnGestureListener() {
    val detector = ButtonGestureDetector(this, scheduler)
    private var anchor = -1L
    private val speechTaps get() = protocol().speechTaps
    private var page: (() -> Unit)? = null

    private var suppressed = false

    // A simultaneous picture tap may cancel a still-provisional speech hold.
    // A short release cannot then buy a page, even if UP beat the touch here.
    fun suppressSideTap() {
        suppressed = true
        page = null
    }

    override fun onDown(event: ButtonEvent): Boolean {
        if (detector.tapCount == 0) suppressed = false else page = null
        if (detector.tapCount == speechTaps) {
            // DOWN only pins the visit. A live HELD sample opens the mic.
            if (speechTaps == 0) anchor = event.downTime
            voice("down", anchor, event)
        }
        return true
    }

    override fun onSingleTapUp(event: ButtonEvent) {
        if (speechTaps == 0) voice("click", anchor, event)
        else anchor = event.eventTime
        page = if (suppressed) null else preparePage(event)
    }

    override fun onSingleTapConfirmed(event: ButtonEvent) {
        val advance = page
        page = null
        advance?.invoke()
    }

    override fun onMultiTap(event: ButtonEvent, tapCount: Int) {
        if (tapCount == 2 && speechTaps == 1) voice("click", anchor, event)
    }

    override fun onMultiTapConfirmed(event: ButtonEvent, tapCount: Int) {
        if (tapCount == 3) newStory(event)
    }

    override fun onLongPress(event: ButtonEvent, precedingTaps: Int) {
        if (precedingTaps == speechTaps) voice("start", anchor, event)
    }

    override fun onHold(event: ButtonEvent, precedingTaps: Int) {
        if (precedingTaps == speechTaps) voice("held", anchor, event)
    }

    override fun onLongPressUp(event: ButtonEvent, precedingTaps: Int) {
        if (precedingTaps == speechTaps) voice("finish", anchor, event)
    }

    override fun onCancel() {
        page = null
        cancelSpeech()
    }
}
