package org.primer.speech

import org.junit.Assert.*
import org.junit.Test
import primer.StoryWords

class LongSpeechTest {
    @Test fun consecutiveSegmentsExceedIntSampleCountWithoutOverflow() {
        val clock = SampleWindow()
        repeat(17000) {
            repeat(159) { clock.advance(800, false) }
            assertEquals(SampleWindow.Update.ROTATE, clock.advance(800, false))
            assertFalse(clock.active)
        }
        assertTrue(clock.enough)
        assertEquals(SampleWindow.Update.ENDPOINT, clock.advance(800, true))
        assertEquals(SampleWindow.Update.NONE, clock.advance(800, false))
        assertTrue(clock.active)
    }

    @Test fun shortEndpointsCountTowardMinimumAudio() {
        val clock = SampleWindow()
        repeat(4) { clock.advance(800, true) }
        assertFalse(clock.enough)
        clock.advance(800, true)
        assertTrue(clock.enough)
    }

    @Test fun rollingSpeechReplacesPartialsAndKeepsRecentDirection() {
        val stream = Segments(rolling = true)
        repeat(1000) {
            val preview = stream.accept("a bear", true)
            if (preview != null) assertEquals(preview, StoryWords.suggestion(preview))
        }
        stream.accept("my name is bear", false)
        val final = stream.finish("make it rain")!!
        assertTrue(final.endsWith("make it rain"))
        val gate = SpeechHold(100, 10, 7)
        gate.edge("down", 100, 450, 450, 450)
        gate.edge("start", 100, 450, 900, 900)
        gate.edge("finish", 100, 450, 1300, 1300)
        assertEquals(StoryWords.suggestion(final), gate.accept(final, 1500))
    }

    @Test fun partialDirectionSurvivesPausesMidRequestAndForcedRotations() {
        val stream = Segments(rolling = true)
        val clock = SampleWindow()
        fun rotate(words: String): String? {
            repeat(159) { clock.advance(800, false) }
            assertEquals(SampleWindow.Update.ROTATE, clock.advance(800, false))
            return stream.accept(words, true)
        }
        assertNull(rotate("can"))
        assertNull(rotate("we"))
        assertNull(rotate("have two"))
        assertEquals("can we have two little bears", stream.accept("little bears", false))
        val phrase = "can we have two little rabbits"
        assertEquals(phrase, rotate("little rabbits"))
        assertNull(rotate(""))
        assertEquals("", rotate("and i"))
        assertEquals("$phrase and i would like a green balloon",
            stream.finish("would like a green balloon"))
    }

    @Test fun keepsLongIdeasIncludingLeadingNegationAndCorrectedPreview() {
        val stream = Segments(rolling = true)
        val start = "no more bears please make a big green dinosaur with a red hat and a yellow scarf"
        assertEquals(start, stream.accept(start, true))
        val next = "$start riding a shiny blue bicycle over the bridge"
        assertEquals(next, stream.accept("riding a shiny blue bicycle over the bridge", true))
        assertEquals("$next with a rabbit", stream.accept("with a rabbit", false))
        assertNull(stream.accept("with a rabbit", false))
        assertEquals("$next with a teddy", stream.finish("with a teddy"))
    }

    @Test fun retirementCannotHideSensitiveContextOrUnknownWordsAtTheBoundary() {
        for ((left, right) in listOf("at" to "five green hills", "i" to "have a bike",
            "we" to "play in the garden", "two" to "three bears", "with" to "my name",
            "my" to "name is bear", "my friend" to "bear", "[unk]" to "more bears")) {
            val stream = Segments(rolling = true)
            stream.accept("bear ".repeat(StoryWords.MAX_WORDS - 1) + left, true)
            stream.accept(right, true)
            repeat(80) { stream.accept("more bears", true) }
            assertNull(stream.finish("rain"))
        }
    }

    @Test fun partialThatWouldExhaustTheWindowCannotRetireConfirmedWords() {
        val stream = Segments(rolling = true)
        val phrase = "no more bears " + "big ".repeat(StoryWords.MAX_WORDS - 5) + "rabbits"
        assertEquals(phrase, stream.accept(phrase, true))
        val extended = stream.accept("and little ducks", false)!!
        assertTrue(extended.endsWith("and little ducks"))
        assertEquals(extended, StoryWords.suggestion(extended))
        assertEquals("$phrase please", stream.finish("please"))
    }

    @Test fun onlyAReleasedAndRenewedRawHoldCanSubmitTheCombinedLongDirection() {
        val gate = SpeechHold(100, 1, 7, SpeechHold.Trigger.LINKED)
        fun event(phase: String, at: Long) = gate.edge(phase, 100, 450, at, at)
        event("down", 450)
        event("start", 900)
        val stream = Segments(rolling = true)
        repeat(60) { i ->
            assertEquals(SpeechHold.Effect.WAIT, event("held", 1450L + i * 1000L))
            if (i % 8 == 0) stream.accept("a little blue rabbit", true)
        }
        assertEquals(SpeechHold.Effect.FINALIZE, event("finish", 61_000))
        val idea = gate.accept(stream.finish("and a big green dinosaur"), 61_500)!!
        assertEquals(37, idea.split(' ').size)
        assertTrue(idea.endsWith("and a big green dinosaur"))
        assertNull(gate.accept(idea, 61_600))
    }

    @Test fun rejectedWordsStayRejectedAcrossLaterValidSegments() {
        for (bad in listOf("[unk]", "my name is bear", "i am a bear", "open settings")) {
            val stream = Segments(rolling = true)
            stream.accept(bad, true)
            repeat(30) { assertNull(stream.accept("more bears", true)) }
            assertNull(stream.finish("make it rain"))
        }
    }

    @Test fun rejectsBadFramesAndOversizedRecognition() {
        val clock = SampleWindow()
        for (size in listOf(-1, 0, 801)) {
            assertThrows(IllegalArgumentException::class.java) { clock.advance(size, false) }
        }
        assertThrows(IllegalArgumentException::class.java) {
            Segments(rolling = true).accept("a".repeat(241), true)
        }
    }
}
