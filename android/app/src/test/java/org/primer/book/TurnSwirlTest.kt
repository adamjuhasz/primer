package org.primer.book

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class TurnSwirlTest {
    private val completed = mutableListOf<Boolean>()
    private val turn = TurnSwirl { completed.add(it) }
    private val scheduled = mutableMapOf<Long, Runnable>()

    private fun frame(now: Long) = turn.firstFrame(now) { task, deadline ->
        scheduled[deadline] = task
    }

    @Test fun synchronousCacheHitWaitsForTwoSecondsFromFirstDraw() {
        turn.result(true)
        assertTrue(scheduled.isEmpty())
        frame(350)
        frame(400)
        assertTrue(completed.isEmpty())
        assertEquals(setOf(2350L), scheduled.keys)
        scheduled.getValue(2350L).run()
        assertEquals(listOf(true), completed)
    }

    @Test fun partialWaitDoesNotRestartTheTimer() {
        frame(100)
        turn.result(true)
        assertTrue(completed.isEmpty())
        scheduled.getValue(2100L).run()
        turn.result(true)
        assertEquals(listOf(true), completed)
    }

    @Test fun slowGenerationAdvancesAsSoonAsReady() {
        frame(100)
        scheduled.getValue(2100L).run()
        assertTrue(completed.isEmpty())
        turn.result(true)
        assertEquals(listOf(true), completed)
    }

    @Test fun cancelledTimerAndLateResultCannotTurnPage() {
        frame(100)
        turn.cancel()
        scheduled.getValue(2100L).run()
        turn.result(true)
        val cached = TurnSwirl { completed.add(it) }
        cached.result(true)
        cached.cancel()
        cached.run()
        assertTrue(completed.isEmpty())
    }

    @Test fun reducedMotionDoesNotRequireDrawingOrDelay() {
        turn.run()
        turn.result(true)
        assertEquals(listOf(true), completed)
        assertTrue(scheduled.isEmpty())
    }

    @Test fun failureCanStopImmediately() {
        frame(200)
        turn.result(false)
        assertEquals(listOf(false), completed)
        scheduled.getValue(2200L).run()
        assertEquals(listOf(false), completed)
    }
}
