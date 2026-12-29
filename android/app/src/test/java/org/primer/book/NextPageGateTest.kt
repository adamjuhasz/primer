package org.primer.book

import org.junit.Assert.*
import org.junit.Test

class NextPageGateTest {
    private val gate = NextPageGate()

    @Test fun onlyAForegroundArrivalCanStartOnePreparation() {
        assertFalse(gate.visible(3, 21, 11)) // cold open
        gate.expect(3, 22, 11)
        assertTrue(gate.visible(3, 22, 11))
        assertFalse(gate.visible(3, 22, 11)) // repeat draw
        assertTrue(gate.stillVisible(3, 22, 11))
        assertFalse(gate.visible(3, 21, 11)) // browse back
        assertFalse(gate.stillVisible(3, 22, 11))
        assertFalse(gate.visible(3, 22, 11)) // wheel return
        gate.expect(3, 23, 11)
        assertTrue(gate.visible(3, 23, 11)) // next real turn
    }

    @Test fun refillCanFollowVisibleTurnsOnlyWithinTheSameBranchAndSession() {
        gate.expect(1, 4, 12)
        assertTrue(gate.visible(1, 4, 12))
        gate.expect(1, 5, 12)
        assertTrue(gate.visible(1, 5, 12))
        assertTrue(gate.continuing(1, 12) { it in 4..14 })
        assertFalse(gate.continuing(1, 12) { it == 4 })
        assertFalse(gate.continuing(1, 13) { true })
        assertFalse(gate.continuing(2, 12) { true })
        gate.clear()
        assertFalse(gate.continuing(1, 12) { true })
    }

    @Test fun staleCompletionsDoNotTransferAcrossSessionsOrSeeds() {
        gate.expect(2, 0, 10)
        assertFalse(gate.visible(3, 0, 10))
        gate.expect(3, 0, 10)
        assertFalse(gate.visible(3, 0, 11))
        gate.expect(3, 1, 11)
        gate.clear()
        assertFalse(gate.stillVisible(3, 0, 11))
        assertFalse(gate.visible(3, 1, 11))
        gate.expect(3, 1, -1)
        assertFalse(gate.visible(3, 1, -1))
    }
}
