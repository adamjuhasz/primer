package org.primer.speech

import org.junit.Assert.*
import org.junit.Test
import org.primer.speech.DoubleHold.Effect.*
import org.primer.speech.RawPresses.Event

class RawPressesTest {
    private val keys = RawPresses()
    private fun edge(phase: String, down: Long, at: Long = down, now: Long = at, session: Long = 1) =
        keys.edge(phase, down, at, now, session)

    private fun secondDown() {
        assertTrue(edge("down", 50).isEmpty())
        assertEquals(listOf(Event("click", 100, 50, 100)), edge("up", 50, 100))
        assertEquals(listOf(Event("down", 100, 450, 450)), edge("down", 450))
    }

    @Test fun threeClicksAndNoThirdHold() {
        secondDown()
        assertEquals(listOf(Event("click", 100, 450, 800)), edge("up", 450, 800))
        assertTrue(edge("down", 950).isEmpty())
        assertEquals(listOf(Event("click", 100, 950, 990)), edge("up", 950, 990))
        assertTrue(edge("down", 1000).isEmpty())
        assertTrue(edge("up", 1000, 1100).isEmpty())
    }

    @Test fun delayedShortReleaseStillCountsOnce() {
        secondDown()
        assertEquals(listOf(Event("click", 100, 450, 800)), edge("up", 450, 800, 1000))
        assertEquals("cancel", edge("up", 450, 800, 1000).single().phase)
    }

    @Test fun staleOrMissingSecondDownRevokesThePendingSingleBeforeItsTimer() {
        for (phase in listOf("down", "held", "up")) {
            keys.reset()
            assertTrue(edge("down", 100).isEmpty())
            assertEquals("click", edge("up", 100, 150).single().phase)
            // No second DOWN reached the classifier in time. The receiver's
            // single-click callback is still queued for uptime 900.
            val broken = when (phase) {
                "down" -> edge(phase, 300, 300, 655)
                "held" -> edge(phase, 300, 750, 755)
                else -> edge(phase, 300, 400, 405)
            }
            assertEquals("cancel", broken.single().phase)
            assertEquals(150L, broken.single().first)
            assertTrue(edge("up", 300, 850).isEmpty())
            assertTrue(edge("down", 1000).isEmpty())
            assertEquals("click", edge("up", 1000, 1050).single().phase)
        }
    }

    @Test fun missingThirdDownRevokesTheDoubleInsteadOfResettingOnTheNextClick() {
        secondDown()
        assertEquals("click", edge("up", 450, 500).single().phase)
        assertEquals("cancel", edge("up", 550, 600).single().phase)
        assertTrue(edge("down", 650).isEmpty())
        assertEquals(listOf(Event("click", 700, 650, 700)), edge("up", 650, 700))
    }

    @Test fun longHoldRefreshesWithoutRestartingAndFinalizesOnce() {
        secondDown()
        val gate = DoubleHold(100, 1, 7, raw = true)
        fun deliver(event: Event) = gate.edge(event.phase, event.first, event.down, event.at, event.at)
        assertEquals(WAIT, deliver(Event("down", 100, 450, 450)))
        assertEquals(2950L, gate.deadline)
        assertEquals(LISTEN, deliver(edge("held", 450, 900).single()))
        repeat(100) {
            val at = 1450L + it * 1000L
            assertEquals(WAIT, deliver(edge("held", 450, at).single()))
            assertTrue(gate.started)
            assertEquals(at + 2500L, gate.deadline)
        }
        assertEquals(FINALIZE, deliver(edge("up", 450, 101000).single()))
        assertEquals(105000L, gate.deadline)
        assertEquals("more bears", gate.accept("more bears", 104999))
        assertNull(gate.accept("more bears", 104999))
        assertTrue(edge("up", 450, 101000).isEmpty())
    }

    @Test fun noExpiredLeaseRevivalOrReplay() {
        for ((at, now) in listOf(1450L to 1450L, 3200L to 3400L, 2800L to 3151L)) {
            val gate = DoubleHold(100, 1, 7, raw = true)
            gate.edge("down", 100, 450, 450, 450)
            gate.edge("start", 100, 450, 900, 900)
            if (at == 1450L) gate.edge("held", 100, 450, at, now)
            assertEquals(DISCARD, gate.edge("held", 100, 450, at, now))
            assertFalse(gate.started)
        }
        secondDown()
        edge("held", 450, 900)
        assertEquals("cancel", edge("held", 450, 3200, 3400).single().phase)
        assertTrue(edge("up", 450, 3450).isEmpty())
    }

    @Test fun focusChangeAndStaleTimerCancel() {
        secondDown()
        assertEquals("cancel", edge("held", 450, 900, session = 2).single().phase)
        keys.reset()
        secondDown()
        assertEquals("cancel", edge("held", 450, 1251).single().phase)
    }

    @Test fun aMissingUpOrFocusChangeDoesNotEatTheNextClick() {
        for (session in listOf(1L, 3300L)) {
            keys.reset()
            secondDown()
            assertEquals("start", edge("held", 450, 955).single().phase)
            assertEquals("cancel", edge("down", 4000, session = session).single().phase)
            assertEquals("click", edge("up", 4000, 4050, session = session).single().phase)
        }
    }

    @Test fun aSecondDownAloneOrMissingFirstSampleCannotOpenTheMic() {
        secondDown()
        assertEquals("cancel", edge("up", 450, 1260).single().phase)
        keys.reset()
        secondDown()
        assertEquals("cancel", edge("held", 450, 1900).single().phase)
        assertTrue(edge("held", 450, 2900).isEmpty())
    }

    @Test fun malformedAndCanceledPressesCannotStart() {
        for (phase in listOf("cancel", "held", "up", "bad")) {
            keys.reset()
            secondDown()
            assertEquals("cancel", edge(phase, 450, 875).single().phase)
        }
    }

    @Test fun coldFinalizeAndLegacyDeadlineArePreserved() {
        for (raw in listOf(true, false)) {
            val gate = DoubleHold(100, 1, 7, raw)
            gate.edge("down", 100, 450, 450, 450)
            gate.edge("start", 100, 450, 900, 900)
            assertEquals(FINALIZE, gate.edge("finish", 100, 450, 1000, 1000, coldStart = true))
            assertEquals(17000L, gate.deadline)
        }
        val legacy = DoubleHold(100, 1, 7)
        legacy.edge("down", 100, 450, 450, 450)
        legacy.edge("start", 100, 450, 900, 900)
        assertEquals(DISCARD, legacy.edge("held", 100, 450, 1450, 1450))
    }
}
