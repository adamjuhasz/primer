package org.primer.speech

import org.junit.Assert.*
import org.junit.Test
import org.primer.speech.DoubleHold.Effect.*

class DoubleHoldTest {
    private val button = DoubleHold(100, 10, 7)
    private fun edge(phase: String, at: Long, now: Long = at) = button.edge(phase, 100, 450, at, now)
    private fun listen() {
        assertEquals(WAIT, edge("down", 450))
        assertEquals(8450L, button.deadline)
        assertEquals(LISTEN, edge("start", 900))
        assertTrue(button.started)
    }

    @Test fun secondDownBeatsThePendingSingleAndOnlyReleaseCanTurnOnce() {
        listen()
        assertEquals(FINALIZE, edge("finish", 8449))
        assertEquals("more bears", button.accept("more bears", 8800))
        assertNull(button.accept("more bears", 8801))
    }
    @Test fun recognitionCanRejectOutOfDomainPhrases() {
        val grammar = StoryGrammar.entries
        assertEquals(grammar.distinct(), grammar)
        assertTrue(grammar.size in 500..900)
        assertTrue(grammar.containsAll(listOf("[unk]", "bears", "banana", "my name is")))
        for (text in listOf("[unk] bears", "my name is banana", "open settings", "my friend bear")) {
            assertNull(Segments().finish(text))
        }
    }
    @Test fun noDeliveryWithoutRelease() {
        listen()
        assertNull(button.accept("more bears", 950))
        assertEquals(DISCARD, edge("finish", 1200))
    }
    @Test fun coldLoadOnlyExtendsThePostReleaseWait() {
        listen()
        val recordingDeadline = button.deadline
        assertEquals(FINALIZE, button.edge("finish", 100, 450, 1600, 1600, coldStart = true))
        assertTrue(button.finalizing)
        assertEquals(8450, recordingDeadline)
        assertEquals(17600, button.deadline)
        assertEquals("more bears", button.accept("more bears", 12900))
        assertNull(button.accept("a banana", 13000))
        assertFalse(button.finalizing)
    }
    @Test fun noFirstClickOrSecondDownOrChangedIdentity() {
        assertEquals(DISCARD, edge("start", 900))
        assertEquals(DISCARD, DoubleHold(100, 10, 1).edge("down", 99, 450, 450, 450))
        assertEquals(DISCARD, DoubleHold(100, 10, 1).edge("down", 100, 451, 451, 451))
        val changed = DoubleHold(100, 10, 1)
        assertEquals(WAIT, changed.edge("down", 100, 300, 300, 300))
        assertEquals(DISCARD, changed.edge("start", 100, 301, 751, 751))
    }
    @Test fun cancellationAndDeadlineAlwaysWin() {
        for ((phase, at) in listOf("cancel" to 1200L, "finish" to 8450L, "finish" to 10450L,
                "start" to 900L, "never" to 1200L)) {
            val gate = DoubleHold(100, 10, 1)
            gate.edge("down", 100, 450, 450, 450)
            gate.edge("start", 100, 450, 900, 900)
            assertEquals(DISCARD, gate.edge(phase, 100, 450, at, at))
            assertNull(gate.accept("a dinosaur", at))
        }
    }
    @Test fun staleEarlyOrReplayedEventCannotStart() {
        for ((at, now) in listOf(899L to 899L, 900L to 899L, 900L to 1251L)) {
            val gate = DoubleHold(100, 10, 1)
            gate.edge("down", 100, 450, 450, 450)
            assertEquals(DISCARD, gate.edge("start", 100, 450, at, now))
        }
    }
    @Test fun focusAndVisitMustStillMatch() {
        listen()
        assertTrue(button.current(10, 7))
        assertFalse(button.current(11, 7))
        assertFalse(button.current(10, 8))
        assertFalse(button.current(-1, 7))
        assertFalse(button.current(10, null))
        button.discard()
        assertFalse(button.current(10, 7))
    }
    @Test fun timeoutOrUnrecognizedFinalDoesNotBuyAPage() {
        for ((text, time) in listOf(null to 1300L, "" to 1300L, "my name is Adam" to 1300L,
                "a bear" to 5200L)) {
            val gate = DoubleHold(100, 10, 1)
            gate.edge("down", 100, 450, 450, 450)
            gate.edge("start", 100, 450, 900, 900)
            assertEquals(FINALIZE, gate.edge("finish", 100, 450, 1200, 1200))
            assertNull(gate.accept(text, time))
        }
    }
    @Test fun partialHypothesesAreReplacedAndPausesAreJoined() {
        val stream = Segments()
        assertEquals("a bear", stream.accept("a bear", false))
        assertNull(stream.accept("a bear", false))
        assertEquals("a dinosaur", stream.accept("a dinosaur", true))
        assertEquals("a dinosaur with a banana", stream.accept("with a banana", false))
        assertEquals("a dinosaur with a banana", stream.finish("with a banana"))
    }
    @Test fun shortFinalWithoutPreviewKeepsRecognizedWordsLocal() {
        listen()
        assertEquals(FINALIZE, edge("finish", 1800))
        val heard = Segments().finish("more there's")
        assertEquals("more there's", heard)
        assertEquals("more bears", button.accept(heard, 1990))
        assertEquals("banana", Segments().finish("banana"))
    }
    @Test fun finalCanReplaceAPreviewWithoutDisplayingRejectedSpeech() {
        val stream = Segments()
        assertEquals("more bears", stream.accept("more bears", false))
        assertEquals("no more bears", stream.finish("no more bears"))
        assertNull(stream.finish("[unk] bears"))
        assertNull(stream.finish("my name is bear"))
    }
    @Test fun noPartialFallbackOrLeakingUnknownWords() {
        val stream = Segments()
        assertEquals("a bear", stream.accept("a bear", false))
        assertNull(stream.finish(""))
        assertEquals("", stream.accept("my name is Adam", true))
        assertNull(stream.finish("more bears"))
        assertThrows(IllegalArgumentException::class.java) { Segments().finish("a".repeat(241)) }
    }
}
