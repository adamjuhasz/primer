package org.primer.speech

import org.junit.Assert.*
import org.junit.Test

class ReleaseCutoffTest {
    @Test fun lateUpDiscardsLaterAudioEvenIfItIsAlreadyInTheQueue() {
        val gate = ReleaseCutoff()
        assertTrue(gate.waitForRelease(1100, 1300))
        assertTrue(gate.waitForRelease(1000, 1350))
        assertFalse(gate.waitForRelease(999, 1350))
        assertTrue(gate.end(1000, 1350))
        assertFalse(gate.waitForRelease(1100, 1350))
        assertFalse(gate.includes(1100))
        assertFalse(gate.includes(1000))
        assertTrue(gate.includes(999))
        assertFalse(gate.end(1200, 1350))
        assertFalse(gate.includes(1100))
    }

    @Test fun futureOrLateReleaseCannotFinalize() {
        for (at in listOf(1001L, 649L, -1L)) {
            val gate = ReleaseCutoff()
            assertFalse(gate.end(at, 1000))
            assertFalse(gate.released)
        }
    }
}
