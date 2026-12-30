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
    private val protocol: () -> PrimerLink.Protocol,
    private val armSpeech: (anchor: Long, event: ButtonEvent) -> Unit = { _, _ -> }
) : ButtonGestureDetector.SimpleOnGestureListener() {
    val detector = ButtonGestureDetector(this, scheduler) { protocol().timing }
    private var anchor = -1L
    private val speechTaps get() = protocol().speechTaps
    private var page: (() -> Unit)? = null
    private var eligiblePrefix = false

    private var suppressed = false

    private fun arm(at: Long, event: ButtonEvent) {
        anchor = at
        if (speechTaps == 0 || eligiblePrefix) armSpeech(at, event)
    }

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
            if (speechTaps == 0) arm(event.downTime, event)
            voice("down", anchor, event)
        }
        return true
    }

    override fun onSingleTapUp(event: ButtonEvent) {
        if (speechTaps == 0) voice("click", anchor, event)
        page = if (suppressed) null else preparePage(event)
        eligiblePrefix = page != null
        if (speechTaps == 1) arm(event.eventTime, event)
    }

    override fun onSingleTapConfirmed(event: ButtonEvent) {
        val advance = page
        page = null
        advance?.invoke()
    }

    override fun onMultiTap(event: ButtonEvent, tapCount: Int) {
        // A reserved release normally arrives as CANCEL. Never commit a reader
        // action even if a relay delivers the short UP before claiming it.
        if (protocol().reserved(tapCount)) {
            detector.cancel()
            return
        }
        if (tapCount == speechTaps + 1) voice("click", anchor, event)
        if (tapCount == speechTaps) arm(event.eventTime, event)
    }

    override fun onMultiTapConfirmed(event: ButtonEvent, tapCount: Int) {
        if (tapCount == speechTaps) cancelSpeech()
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
