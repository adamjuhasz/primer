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
