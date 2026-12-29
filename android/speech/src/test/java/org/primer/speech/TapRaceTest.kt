package org.primer.speech

import org.junit.Assert.*
import org.junit.Test
import org.primer.speech.DoubleHold.Effect

class TapRaceTest {
    private fun recording(raw: Boolean) = DoubleHold(100, 1, 42, raw).apply {
        assertFalse(deferTap(175))
        assertEquals(Effect.WAIT, edge("down", 100, 200, 200, 210))
        assertEquals(Effect.LISTEN, edge("start", 100, 200, 650, 670))
    }

    @Test fun tapOvertakingReleaseDoesNotCancelOrDuplicateTheVoiceTurn() {
        for (raw in listOf(false, true)) {
            val turn = recording(raw)
            assertTrue(turn.deferTap(1300))
            assertTrue(turn.deferTap(1320))
            assertEquals(1650L, turn.tapDeadline)
            assertEquals(Effect.FINALIZE, turn.edge("finish", 100, 200, 1290, 1450))
            assertTrue(turn.tapped && turn.finalizing)
            assertTrue(turn.deferTap(1600))
            assertEquals("more bears", turn.accept("more bears", 1700))
            assertNull(turn.accept("more bears", 1800))
            assertFalse(turn.deferTap(1850))
        }
    }

    @Test fun tapWhileStillPhysicallyHeldCannotSpendOrSubmit() {
        val turn = recording(true)
        assertTrue(turn.deferTap(1300))
        assertTrue(turn.deferTap(1450))
        assertEquals(1650L, turn.tapDeadline)
        assertEquals(Effect.DISCARD, turn.edge("finish", 100, 200, 1350, 1500))
        assertNull(turn.accept("more bears", 1700))
    }

    @Test fun delayedTouchUsesPhysicalTimeInBothDeliveryOrders() {
        for (raw in listOf(false, true)) {
            val before = recording(raw)
            assertTrue(before.deferTap(1300, 1400))
            assertEquals(1650L, before.tapDeadline)
            assertEquals(Effect.DISCARD, before.edge("finish", 100, 200, 1350, 1450))
            assertNull(before.accept("more bears", 1500))
            val after = recording(raw)
            assertEquals(Effect.FINALIZE, after.edge("finish", 100, 200, 1350, 1375))
            assertTrue(after.deferTap(1300, 1400))
            assertFalse(after.started)
            assertNull(after.accept("more bears", 1500))
            val released = recording(raw)
            assertEquals(Effect.FINALIZE, released.edge("finish", 100, 200, 1350, 1375))
            assertTrue(released.deferTap(1360, 1400))
            assertEquals("more bears", released.accept("more bears", 1500))
        }
    }

    @Test fun failedSpeechAfterExplicitTapAllowsOneFallbackWhileFinalizingOnly() {
        val turn = recording(true)
        assertEquals(Effect.FINALIZE, turn.edge("finish", 100, 200, 1000, 1100))
        assertTrue(turn.deferTap(1200))
        assertTrue(turn.tapped && turn.finalizing)
        assertNull(turn.accept(null, 1250))
        assertFalse(turn.finalizing)
    }
}
