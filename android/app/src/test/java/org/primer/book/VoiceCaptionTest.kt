package org.primer.book

import org.junit.Assert.*
import org.junit.Test

class VoiceCaptionTest {
    private val caption = VoiceCaption { it }

    @Test fun shortFinalSurvivesMicCleanupAndTheReturnAnimation() {
        caption.cue("Listening")
        caption.cue("Thinking")
        caption.cue(null)
        caption.setWaiting(true, "more bears")
        val drawn = caption.lines
        assertEquals(listOf("more bears"), drawn)
        caption.cue(null)
        caption.cue("Thinking")
        assertSame(drawn, caption.lines)
        caption.setWaiting(false)
        assertTrue(caption.lines.isEmpty())
    }

    @Test fun finalReplacesPreviewAndWrapsWithoutDroppingTheFirstWord() {
        caption.cue("more bears")
        val phrase = "no more bears in the forest please add a little dinosaur with a banana"
        caption.setWaiting(true, phrase)
        assertTrue(caption.lines.size > 1)
        assertTrue(caption.lines.all { it.length in 1..28 })
        assertEquals(phrase, caption.lines.joinToString(" "))
    }

    @Test fun interruptedAndFailedTurnsLeaveNoCaptionForAnotherPage() {
        caption.setWaiting(true, "banana")
        caption.setWaiting(false)
        caption.setWaiting(true)
        assertTrue(caption.lines.isEmpty())
        caption.setWaiting(false)
        caption.cue("Listening")
        assertEquals(listOf("Listening"), caption.lines)
        caption.setWaiting(true, "rain")
        caption.setWaiting(false)
        assertTrue(caption.lines.isEmpty())
    }
}
