package org.primer.speech

import org.junit.Assert.*
import org.junit.Test
import org.primer.speech.SpeechHold.Effect.*
import primer.ButtonGestureDetector.Configuration

class SpeechHoldTest {
    @Test fun nonDefaultTimingControlsStartRenewalTouchAndReleaseTogether() {
        val timing = Configuration(firstSampleMs = 950, longPressTimeout = 950,
            deliveryMs = 500, leaseMs = 3500)
        fun linked() = SpeechHold(150, 10, 7, SpeechHold.Trigger.LINKED, timing).apply {
            assertEquals(WAIT, edge("down", 150, 500, 500, 1000))
            assertEquals(4000L, deadline)
        }
        assertEquals(DISCARD, linked().edge("start", 150, 500, 1449, 1450))
        assertEquals(DISCARD, linked().edge("start", 150, 500, 1951, 1951))
        val hold = linked()
        assertEquals(LISTEN, hold.edge("start", 150, 500, 1450, 1950))
        assertEquals(4950L, hold.deadline)
        assertEquals(WAIT, hold.edge("held", 150, 500, 4250, 4750))
        assertEquals(7750L, hold.deadline)
        assertTrue(hold.deferTap(4800))
        assertEquals(5300L, hold.tapDeadline)
        assertEquals(FINALIZE, hold.edge("finish", 150, 500, 4800, 5300))

        val interval = SpeechPress()
        interval.edge("down", 500, 500, true, timing.leaseMs)
        interval.edge("held", 500, 3500, true, timing.leaseMs)
        assertTrue(interval.contains(6999))
        assertFalse(interval.contains(7000))
        val gate = ReleaseCutoff(timing.deliveryMs)
        assertTrue(gate.waitForRelease(4800, 5300))
        assertTrue(gate.end(4800, 5300))
        assertFalse(gate.includes(4800))
        assertFalse(ReleaseCutoff(200).end(4800, 5001))
    }

    private fun direct() = SpeechHold(100, 10, 7, SpeechHold.Trigger.DIRECT).apply {
        assertEquals(WAIT, edge("down", 100, 100, 100, 100))
    }

    @Test fun directHoldRenewsUntilMatchingReleaseAndSubmitsOnce() {
        val hold = direct()
        assertEquals(LISTEN, hold.edge("start", 100, 100, 550, 550))
        for (at in 1550L..60550L step 1000L) {
            assertEquals(WAIT, hold.edge("held", 100, 100, at, at))
            assertTrue(hold.started)
        }
        assertEquals(FINALIZE, hold.edge("finish", 100, 100, 61000, 61100))
        assertEquals(65100L, hold.deadline)
        assertEquals("more bears", hold.accept("more bears", 65099))
        assertNull(hold.accept("more bears", 65100))
    }

    @Test fun directHoldRejectsStaleSamplesAndWrongOrigins() {
        assertEquals(DISCARD, direct().edge("start", 100, 100, 550, 901))
        assertEquals(DISCARD, direct().edge("start", 100, 100, 549, 549))
        assertEquals(DISCARD, direct().edge("start", 100, 101, 551, 551))
        assertEquals(DISCARD, direct().edge("start", 99, 100, 550, 550))
        val hold = direct()
        assertEquals(LISTEN, hold.edge("start", 100, 100, 550, 550))
        assertEquals(DISCARD, hold.edge("finish", 100, 100, 3050, 3050))
        assertFalse(hold.current(10, 7))
        val linked = SpeechHold(100, 10, 7, SpeechHold.Trigger.LINKED)
        assertEquals(DISCARD, linked.edge("down", 100, 100, 100, 100))
    }

    @Test fun directHoldConsumesTouchesBeforeListeningAndDuringCapture() {
        val early = direct()
        assertTrue(early.deferTap(200))
        assertEquals(DISCARD, early.edge("start", 100, 100, 550, 550))
        val hold = direct()
        assertEquals(LISTEN, hold.edge("start", 100, 100, 550, 550))
        assertTrue(hold.deferTap(600))
        assertEquals(DISCARD, hold.edge("finish", 100, 100, 650, 650))
        assertNull(hold.accept("more bears", 700))
    }

    private val button = SpeechHold(100, 10, 7)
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
        assertEquals(DISCARD, SpeechHold(100, 10, 1).edge("down", 99, 450, 450, 450))
        assertEquals(DISCARD, SpeechHold(100, 10, 1).edge("down", 100, 451, 451, 451))
        val changed = SpeechHold(100, 10, 1)
        assertEquals(WAIT, changed.edge("down", 100, 300, 300, 300))
        assertEquals(DISCARD, changed.edge("start", 100, 301, 751, 751))
    }
    @Test fun cancellationAndDeadlineAlwaysWin() {
        for ((phase, at) in listOf("cancel" to 1200L, "finish" to 8450L, "finish" to 10450L,
                "start" to 900L, "never" to 1200L)) {
            val gate = SpeechHold(100, 10, 1)
            gate.edge("down", 100, 450, 450, 450)
            gate.edge("start", 100, 450, 900, 900)
            assertEquals(DISCARD, gate.edge(phase, 100, 450, at, at))
            assertNull(gate.accept("a dinosaur", at))
        }
    }
    @Test fun staleEarlyOrReplayedEventCannotStart() {
        for ((at, now) in listOf(899L to 899L, 900L to 899L, 900L to 1251L)) {
            val gate = SpeechHold(100, 10, 1)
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
            val gate = SpeechHold(100, 10, 1)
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
