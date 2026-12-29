package org.primer.book

import primer.ButtonEvent
import primer.ButtonGestureDetector

/** Reader bindings. The detector knows nothing about pages, payment or the microphone. */
internal class ReaderButtonGestures(
    scheduler: ButtonGestureDetector.Scheduler,
    private val preparePage: (ButtonEvent) -> (() -> Unit)?,
    private val newStory: (ButtonEvent) -> Unit,
    private val voice: (phase: String, firstUp: Long, event: ButtonEvent) -> Unit,
    private val cancelSpeech: () -> Unit
) : ButtonGestureDetector.SimpleOnGestureListener() {
    val detector = ButtonGestureDetector(this, scheduler)
    private var firstUp = -1L
    private var page: (() -> Unit)? = null

    override fun onDown(event: ButtonEvent): Boolean {
        if (detector.tapCount == 1) {
            page = null
            voice("down", firstUp, event)
        }
        return true
    }

    override fun onSingleTapUp(event: ButtonEvent) {
        firstUp = event.eventTime
        page = preparePage(event)
    }

    override fun onSingleTapConfirmed(event: ButtonEvent) {
        val advance = page
        page = null
        advance?.invoke()
    }

    override fun onMultiTap(event: ButtonEvent, tapCount: Int) {
        if (tapCount == 2) voice("click", firstUp, event)
    }

    override fun onMultiTapConfirmed(event: ButtonEvent, tapCount: Int) {
        if (tapCount == 3) newStory(event)
    }

    override fun onLongPress(event: ButtonEvent, precedingTaps: Int) {
        if (precedingTaps == 1) voice("start", firstUp, event)
    }

    override fun onHold(event: ButtonEvent, precedingTaps: Int) {
        if (precedingTaps == 1) voice("held", firstUp, event)
    }

    override fun onLongPressUp(event: ButtonEvent, precedingTaps: Int) {
        if (precedingTaps == 1) voice("finish", firstUp, event)
    }

    override fun onCancel() {
        page = null
        cancelSpeech()
    }
}
