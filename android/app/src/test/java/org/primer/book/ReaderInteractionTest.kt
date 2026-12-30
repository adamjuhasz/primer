package org.primer.book

import org.junit.Assert.*
import org.junit.Test
import org.primer.book.ReaderAction.*

class ReaderInteractionTest {
    private val ready = ReaderState(true, false, false, false, false, true, true, false, false, Pending.NONE)
    private fun ReaderState.on(input: ReaderInput) = ReaderInteractionController.decide(input, this)

    @Test fun onlyManualInputsHaveAPacingDelay() {
        val cold = ready.copy(cooling = true)
        for (input in listOf(ReaderInput.SPEAK, ReaderInput.SIDE_TAP, ReaderInput.TAP))
            assertEquals(IGNORE, cold.on(input))
        assertEquals(ADVANCE, cold.on(ReaderInput.AUTOPLAY))
        assertEquals(CONTINUE_PROMPT, cold.on(ReaderInput.END_SET))
        assertEquals(RESET, cold.on(ReaderInput.RESET))
        assertEquals(ARM, ready.on(ReaderInput.SIDE_TAP))
        assertEquals(ADVANCE, ready.on(ReaderInput.TAP))
        assertEquals(LISTEN, ready.on(ReaderInput.SPEAK))
    }

    @Test fun cancellationWinsOverPlaybackAndNavigation() {
        val playing = ready.copy(narrating = true, canPause = true)
        for (detent in listOf(ReaderInput.FORWARD, ReaderInput.BACKWARD)) {
            assertEquals(CANCEL_AUTO, playing.copy(pending = Pending.AUTOMATIC).on(detent))
            assertEquals(PAUSE, playing.copy(revealing = true).on(detent))
            assertEquals(CUE, playing.copy(canPause = false).on(detent))
        }
        val manual = ready.copy(waiting = true, pending = Pending.MANUAL)
        assertEquals(IGNORE, manual.on(ReaderInput.FORWARD))
        assertEquals(BROWSE, manual.on(ReaderInput.BACKWARD))
        assertEquals(RESET, manual.on(ReaderInput.RESET))
        assertEquals(CUE, playing.on(ReaderInput.RESET))
        assertEquals(CUE, playing.on(ReaderInput.TAP))
    }

    @Test fun navigationAndSpeechNeverStartBehindSliderOrOnInterrupt() {
        for (state in listOf(ready.copy(active = false), ready.copy(slider = true),
            ready.copy(revealing = true), ready.copy(waiting = true))) {
            for (input in listOf(ReaderInput.TAP, ReaderInput.SIDE_TAP, ReaderInput.SPEAK,
                ReaderInput.AUTOPLAY, ReaderInput.END_SET))
                assertEquals(IGNORE, state.on(input))
        }
        for (state in listOf(ready.copy(visible = false), ready.copy(cached = false), ready.copy(narrating = true)))
            assertEquals(IGNORE, state.on(ReaderInput.SPEAK))
    }

    @Test fun interruptedResetCannotRearmEvenIfFocusReturnsInSameMillisecond() {
        val session = ReaderSession()
        session.focus(18)
        val voice = session.ticket
        session.beginReset()
        assertFalse(session.current(voice))
        session.focus(-1)
        session.invalidate()
        session.abandonReset()
        session.focus(18)
        assertFalse(session.changedStory(490))
        assertTrue(session.cooling(989))
        assertFalse(session.cooling(990))
        session.manualTurn(2000)
        session.beginReset()
        assertTrue(session.changedStory(2100))
        assertTrue(session.cooling(3999))
        assertFalse(session.cooling(4000))
        assertFalse(session.changedStory(4100))
    }
}
