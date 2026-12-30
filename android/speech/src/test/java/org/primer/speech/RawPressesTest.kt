package org.primer.speech

import org.junit.Assert.*
import org.junit.Test
import org.primer.speech.SpeechHold.Effect.*
import primer.ButtonEvent
import primer.ButtonGestureDetector

class RawPressesTest {
    private class Clock : ButtonGestureDetector.Scheduler {
        private val pending = mutableMapOf<Runnable, Long>()
        private var now = 0L
        override fun uptimeMillis() = now
        override fun postAtTime(task: Runnable, uptimeMillis: Long) { pending[task] = uptimeMillis }
        override fun removeCallbacks(task: Runnable) { pending.remove(task) }

        fun advance(at: Long) {
            require(at >= now)
            while (true) {
                val next = pending.minByOrNull { it.value } ?: break
                if (next.value > at) break
                now = next.value
                pending.remove(next.key)
                next.key.run()
            }
            now = at
        }
    }

    private data class Event(val phase: String, val first: Long, val down: Long, val at: Long)
    private var clock = Clock()
    private val events = mutableListOf<Event>()
    private val confirmed = mutableListOf<Int>()
    private val veryLong = mutableListOf<Long>()
    private var first = -1L
    private val listener = object : ButtonGestureDetector.SimpleOnGestureListener() {
        private fun record(phase: String, event: ButtonEvent) {
            events.add(Event(phase, first, event.downTime, event.eventTime))
        }
        override fun onDown(event: ButtonEvent): Boolean {
            if (keys.tapCount == 1) record("down", event)
            return true
        }
        override fun onSingleTapUp(event: ButtonEvent) {
            first = event.eventTime
            record("click", event)
        }
        override fun onSingleTapConfirmed(event: ButtonEvent) {
            record("confirmed", event)
        }
        override fun onMultiTap(event: ButtonEvent, tapCount: Int) {
            record("tap$tapCount", event)
        }
        override fun onMultiTapConfirmed(event: ButtonEvent, tapCount: Int) {
            confirmed.add(tapCount)
        }
        override fun onLongPress(event: ButtonEvent, precedingTaps: Int) {
            assertEquals(1, precedingTaps)
            record("start", event)
        }
        override fun onHold(event: ButtonEvent, precedingTaps: Int) {
            assertEquals(1, precedingTaps)
            record("held", event)
        }
        override fun onVeryLongPress(event: ButtonEvent, precedingTaps: Int) {
            assertEquals(1, precedingTaps)
            veryLong.add(event.eventTime)
        }
        override fun onLongPressUp(event: ButtonEvent, precedingTaps: Int) {
            assertEquals(1, precedingTaps)
            record("finish", event)
        }
        override fun onCancel() {
            events.add(Event("cancel", first, -1, clock.uptimeMillis()))
        }
    }
    private var keys: ButtonGestureDetector = ButtonGestureDetector(listener, clock)

    // cancel() intentionally retains anti-replay timestamps. Each independent
    // scenario reuses the original physical times with a fresh detector.
    private fun newTimeline() {
        keys.cancel()
        clock = Clock()
        confirmed.clear()
        veryLong.clear()
        first = -1
        keys = ButtonGestureDetector(listener, clock)
    }

    private fun edge(phase: String?, down: Long, at: Long = down, now: Long = at, session: Long = 1,
                     previous: Long = -1, until: Long = -1): List<Event> {
        events.clear()
        clock.advance(now)
        keys.onButtonEvent(ButtonEvent.from(phase, down, at, session, previous, until))
        return events.toList()
    }

    private fun secondDown(): Event {
        assertTrue(edge("down", 50).isEmpty())
        assertEquals(listOf(Event("click", 100, 50, 100)), edge("up", 50, 100, until = 450))
        val event = edge("down", 450, previous = 50).single()
        assertEquals(Event("down", 100, 450, 450), event)
        return event
    }

    @Test fun threeClicksAndNoThirdHold() {
        secondDown()
        assertEquals(listOf(Event("tap2", 100, 450, 800)), edge("up", 450, 800, previous = 50, until = 1150))
        assertTrue(edge("down", 950, previous = 450).isEmpty())
        assertEquals(listOf(Event("tap3", 100, 950, 990)), edge("up", 950, 990, previous = 450, until = 1340))
        assertTrue(edge("down", 1000, previous = 950).isEmpty())
        assertTrue(edge("up", 1000, 1100, previous = 950, until = 1450).isEmpty())
        assertEquals(listOf(3), confirmed)
    }

    @Test fun delayedShortReleaseStillCountsOnce() {
        secondDown()
        assertEquals(listOf(Event("tap2", 100, 450, 800)), edge("up", 450, 800, 1000, previous = 50, until = 1150))
        assertEquals("cancel", edge("up", 450, 800, 1000, previous = 50, until = 1150).single().phase)
    }

    @Test fun staleOrMissingSecondDownRevokesThePendingSingleBeforeItsTimer() {
        for (phase in listOf("down", "held", "up")) {
            newTimeline()
            assertTrue(edge("down", 100).isEmpty())
            assertEquals("click", edge("up", 100, 150, until = 500).single().phase)
            // No valid second DOWN reached the detector before confirmation.
            val broken = when (phase) {
                "down" -> edge(phase, 300, 300, 655, previous = 100)
                "held" -> edge(phase, 300, 750, 755, previous = 100)
                else -> edge(phase, 300, 400, 405, previous = 100)
            }
            assertEquals("cancel", broken.single().phase)
            assertEquals(150L, broken.single().first)
            assertTrue(edge("up", 300, 850, previous = 100).isEmpty())
            clock.advance(900)
            assertTrue(events.isEmpty())
            assertTrue(edge("down", 1000).isEmpty())
            assertEquals("click", edge("up", 1000, 1050, until = 1400).single().phase)
        }
    }

    @Test fun missingThirdDownRevokesTheDoubleInsteadOfResettingOnTheNextClick() {
        secondDown()
        assertEquals("tap2", edge("up", 450, 500, previous = 50, until = 850).single().phase)
        assertEquals("cancel", edge("up", 550, 600, previous = 450, until = 950).single().phase)
        assertTrue(edge("down", 650).isEmpty())
        assertEquals(listOf(Event("click", 700, 650, 700)), edge("up", 650, 700, until = 1050))
        edge("confirm", 650, 1100)
        assertTrue(confirmed.isEmpty())
        assertEquals(Event("confirmed", 700, 650, 700), events.last())
    }

    @Test fun longHoldRefreshesWithoutRestartingAndFinalizesOnce() {
        val down = secondDown()
        val gate = SpeechHold(down.first, 1, 7, SpeechHold.Trigger.LINKED)
        fun deliver(event: Event) = gate.edge(event.phase, event.first, event.down, event.at, clock.uptimeMillis())
        assertEquals(WAIT, deliver(down))
        assertEquals(2950L, gate.deadline)
        assertEquals(LISTEN, deliver(edge("held", 450, 900, previous = 50).single()))
        repeat(100) {
            val at = 1450L + it * 1000L
            assertEquals(WAIT, deliver(edge("held", 450, at, previous = 50).single()))
            assertTrue(gate.started)
            assertEquals(at + 2500L, gate.deadline)
        }
        assertEquals(FINALIZE, deliver(edge("up", 450, 101000, previous = 50).single()))
        assertEquals(listOf(3450L), veryLong)
        assertEquals(105000L, gate.deadline)
        assertEquals("more bears", gate.accept("more bears", 104999))
        assertNull(gate.accept("more bears", 104999))
        assertTrue(edge("up", 450, 101000, previous = 50).isEmpty())
    }

    @Test fun noExpiredLeaseRevivalOrReplay() {
        for ((at, now) in listOf(1450L to 1450L, 3200L to 3400L, 2800L to 3151L)) {
            val gate = SpeechHold(100, 1, 7, SpeechHold.Trigger.LINKED)
            gate.edge("down", 100, 450, 450, 450)
            gate.edge("start", 100, 450, 900, 900)
            if (at == 1450L) gate.edge("held", 100, 450, at, now)
            assertEquals(DISCARD, gate.edge("held", 100, 450, at, now))
            assertFalse(gate.started)
        }
        secondDown()
        edge("held", 450, 900, previous = 50)
        assertEquals("cancel", edge("held", 450, 3200, 3400, previous = 50).single().phase)
        assertTrue(edge("up", 450, 3450, previous = 50).isEmpty())
    }

    @Test fun focusChangeAndStaleTimerCancel() {
        secondDown()
        assertEquals("cancel", edge("held", 450, 900, session = 2, previous = 50).single().phase)
        newTimeline()
        secondDown()
        assertEquals("cancel", edge("held", 450, 1251, previous = 50).single().phase)
    }

    @Test fun aMissingUpOrFocusChangeDoesNotEatTheNextClick() {
        for (session in listOf(1L, 3300L)) {
            newTimeline()
            secondDown()
            assertEquals("start", edge("held", 450, 955, previous = 50).single().phase)
            assertEquals("cancel", edge("down", 4000, session = session).single().phase)
            assertEquals("click", edge("up", 4000, 4050, session = session, until = 4400).single().phase)
        }
    }

    @Test fun aSecondDownAloneOrMissingFirstSampleCannotOpenTheMic() {
        secondDown()
        assertEquals("cancel", edge("up", 450, 1260, previous = 50).single().phase)
        newTimeline()
        secondDown()
        assertEquals("cancel", edge("held", 450, 1900, previous = 50).single().phase)
        assertTrue(edge("held", 450, 2900, previous = 50).isEmpty())
    }

    @Test fun malformedAndCanceledPressesCannotStart() {
        for (phase in listOf("cancel", "held", "up", "bad", null)) {
            newTimeline()
            secondDown()
            assertEquals("cancel", edge(phase, 450, 875, previous = 50).single().phase)
        }
    }

    @Test fun rawGateAcceptsAnOsLinkedLongerGap() {
        edge("down", 50)
        edge("up", 50, 100, until = 700)
        val down = edge("down", 700, previous = 50).single()
        val gate = SpeechHold(down.first, 1, 7, SpeechHold.Trigger.LINKED)
        assertEquals(WAIT, gate.edge(down.phase, down.first, down.down, down.at, down.at))
        val start = edge("held", 700, 1150, previous = 50).single()
        assertEquals(LISTEN, gate.edge(start.phase, start.first, start.down, start.at, start.at))
    }

    @Test fun mismatchedHoldCannotStartCaptureOrConfirmTheClick() {
        for (link in listOf(-1L, 49L)) {
            newTimeline()
            secondDown()
            assertEquals("cancel", edge("held", 450, 900, previous = link).single().phase)
            assertTrue(edge("up", 450, 950, previous = 50).isEmpty())
            clock.advance(3000)
            assertTrue(events.isEmpty())
            assertTrue(confirmed.isEmpty())
        }
    }

    @Test fun coldFinalizeAndLegacyDeadlineArePreserved() {
        val down = secondDown()
        val start = edge("held", 450, 900, previous = 50).single()
        val up = edge("up", 450, 1000, previous = 50).single()
        for (raw in listOf(true, false)) {
            val gate = SpeechHold(100, 1, 7, if (raw) SpeechHold.Trigger.LINKED else SpeechHold.Trigger.CLASSIFIED)
            fun deliver(event: Event) = gate.edge(event.phase, event.first, event.down, event.at, event.at, coldStart = true)
            assertEquals(WAIT, deliver(down))
            assertEquals(LISTEN, deliver(start))
            assertEquals(FINALIZE, deliver(up))
            assertEquals(17000L, gate.deadline)
        }
        val legacy = SpeechHold(100, 1, 7)
        legacy.edge("down", 100, 450, 450, 450)
        legacy.edge("start", 100, 450, 900, 900)
        assertEquals(DISCARD, legacy.edge("held", 100, 450, 1450, 1450))
    }
}
