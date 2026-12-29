package primer

import org.junit.Assert.*
import org.junit.Test
import primer.ButtonEvent.Action.*

class ButtonGestureDetectorTest {
    private class Clock : ButtonGestureDetector.Scheduler {
        private var now = 0L
        private val queue = mutableListOf<Pair<Long, Runnable>>()
        override fun uptimeMillis() = now
        override fun postAtTime(task: Runnable, uptimeMillis: Long) {
            queue.add(uptimeMillis to task)
        }
        override fun removeCallbacks(task: Runnable) {
            queue.removeAll { it.second === task }
        }
        fun pendingTask() = queue.single().second
        fun advance(to: Long) {
            require(to >= now)
            while (true) {
                val next = queue.minByOrNull { it.first } ?: break
                if (next.first > to) break
                queue.remove(next)
                now = maxOf(now, next.first)
                next.second.run()
            }
            now = to
        }
    }

    private val clock = Clock()
    private val gestures = mutableListOf<String>()
    private val confirmedCounts = mutableListOf<Int>()
    private var cancellations = 0
    private var accept = true
    private val listener = object : ButtonGestureDetector.SimpleOnGestureListener() {
        override fun onDown(event: ButtonEvent) = accept
        override fun onSingleTapUp(event: ButtonEvent) { gestures.add("tap") }
        override fun onSingleTapConfirmed(event: ButtonEvent) { gestures.add("confirmed") }
        override fun onMultiTap(event: ButtonEvent, tapCount: Int) { gestures.add("multi:$tapCount") }
        override fun onMultiTapConfirmed(event: ButtonEvent, tapCount: Int) { confirmedCounts.add(tapCount) }
        override fun onLongPress(event: ButtonEvent, precedingTaps: Int) { gestures.add("long:$precedingTaps") }
        override fun onVeryLongPress(event: ButtonEvent, precedingTaps: Int) { gestures.add("very:$precedingTaps") }
        override fun onHold(event: ButtonEvent, precedingTaps: Int) { gestures.add("held:$precedingTaps") }
        override fun onLongPressUp(event: ButtonEvent, precedingTaps: Int) { gestures.add("up:$precedingTaps") }
        override fun onCancel() { cancellations++ }
    }
    private var detector = ButtonGestureDetector(listener, clock)
    private fun send(action: ButtonEvent.Action, down: Long, at: Long = down, session: Long = 1L): Boolean {
        clock.advance(at)
        return detector.onButtonEvent(ButtonEvent(action, down, at, session))
    }
    private fun tap(down: Long, up: Long) {
        send(DOWN, down)
        send(UP, down, up)
    }

    @Test fun singleIsProvisionalFor750MillisAfterRelease() {
        tap(100, 450)
        clock.advance(1199)
        assertEquals(listOf("tap"), gestures)
        clock.advance(1200)
        assertEquals(listOf("tap", "confirmed"), gestures)
        clock.advance(5000)
        assertEquals(listOf("tap", "confirmed"), gestures)
    }

    @Test fun fullGapAndFullShortPressStillCountAsATap() {
        tap(100, 150)
        tap(500, 850)
        tap(1200, 1550)
        assertEquals(listOf(3), confirmedCounts)
        clock.advance(3000)
        assertEquals(listOf("tap", "multi:2", "multi:3"), gestures)
        assertEquals(listOf(3), confirmedCounts)
    }

    @Test fun doubleWaitsForPotentialThirdPress() {
        tap(100, 150)
        tap(200, 250)
        clock.advance(999)
        assertTrue(confirmedCounts.isEmpty())
        clock.advance(1000)
        assertEquals(listOf(2), confirmedCounts)
        assertEquals(listOf("tap", "multi:2"), gestures)
    }

    @Test fun delayedInRangeDownStillReplacesPendingSingle() {
        tap(100, 150)
        clock.advance(850)
        assertTrue(detector.onButtonEvent(ButtonEvent(DOWN, 500, 500, 1)))
        assertTrue(detector.onButtonEvent(ButtonEvent(UP, 500, 550, 1)))
        clock.advance(1500)
        assertEquals(listOf("tap", "multi:2"), gestures)
        assertEquals(listOf(2), confirmedCounts)
    }

    @Test fun oneMillisecondBeyondGapCannotMakeADouble() {
        tap(100, 150)
        tap(501, 551)
        clock.advance(2000)
        assertFalse(gestures.contains("multi:2"))
    }

    @Test fun rapidFourthPressDoesNotExtendTriple() {
        // Relative timing of a physical three-click burst, then one extra click.
        tap(1000, 1164)
        tap(1285, 1449)
        tap(1528, 1696)
        tap(1750, 1800)
        clock.advance(3000)
        assertEquals(listOf("multi:2", "multi:3"), gestures.filter { it.startsWith("multi:") })
    }

    @Test fun secondDownCancelsSingleBeforeFirstPhysicalHoldSample() {
        tap(100, 150)
        send(DOWN, 500)
        clock.advance(949) // The single would have fired at 900.
        assertEquals(listOf("tap"), gestures)
        send(HELD, 500, 950)
        send(HELD, 500, 1500)
        send(UP, 500, 1550)
        clock.advance(5000)
        assertEquals(listOf("tap", "long:1", "held:1", "up:1"), gestures)
    }

    @Test fun solitaryHoldRequiresPhysicalSamplesEvenForVeryLongPress() {
        send(DOWN, 100)
        send(HELD, 100, 550)
        send(HELD, 100, 1100)
        send(HELD, 100, 2100)
        clock.advance(3150)
        assertEquals(listOf("long:0", "held:0", "held:0"), gestures)
        send(HELD, 100, 3200)
        assertEquals(1, gestures.count { it == "very:0" })
        repeat(8) { send(HELD, 100, 4200L + it * 1000L) }
        send(UP, 100, 11300)
        assertEquals(1, gestures.count { it == "very:0" })
        assertEquals(1, gestures.count { it == "long:0" })
        assertEquals("up:0", gestures.last())
        assertFalse(gestures.contains("confirmed"))
    }

    @Test fun longReleaseWithoutASampleIsNeitherTapNorHold() {
        tap(100, 451)
        tap(1000, 1800)
        clock.advance(5000)
        assertTrue(gestures.isEmpty())
    }

    @Test fun customThresholdWaitsForAPhysicalSampleAfterOneSecond() {
        detector = ButtonGestureDetector(listener, clock, ButtonGestureDetector.Configuration(longPressTimeout = 1000))
        send(DOWN, 100)
        assertTrue(send(HELD, 100, 550))
        clock.advance(1100)
        assertTrue(gestures.isEmpty())
        assertTrue(send(HELD, 100, 1550))
        clock.advance(3100)
        assertEquals(listOf("long:0"), gestures)
        assertTrue(send(HELD, 100, 3550))
        send(UP, 100, 3600)
        assertEquals(listOf("long:0", "held:0", "very:0", "up:0"), gestures)
        assertEquals(0, cancellations)
    }

    @Test fun customThresholdCannotExtendTheFirstPhysicalSampleWindow() {
        detector = ButtonGestureDetector(listener, clock, ButtonGestureDetector.Configuration(longPressTimeout = 1000))
        for (delay in listOf(801L, 1000L)) {
            val down = clock.uptimeMillis() + 100
            send(DOWN, down)
            assertFalse(send(HELD, down, down + delay))
            assertFalse(send(HELD, down, down + 1450))
            assertFalse(send(UP, down, down + 1500))
        }
        assertTrue(gestures.isEmpty())
        assertEquals(2, cancellations)
    }

    @Test fun cancellingInsideTapUpCannotScheduleConfirmation() {
        detector = ButtonGestureDetector(object : ButtonGestureDetector.OnGestureListener by listener {
            override fun onSingleTapUp(event: ButtonEvent) {
                listener.onSingleTapUp(event)
                detector.cancel()
            }
            override fun onCancel() {
                listener.onCancel()
                detector.cancel()
            }
        }, clock)
        tap(100, 150)
        clock.advance(1000)
        assertEquals(listOf("tap"), gestures)
        assertEquals(1, cancellations)
    }

    @Test fun cancellationInsideHoldSuppressesVeryLongPressFromSameSample() {
        detector = ButtonGestureDetector(object : ButtonGestureDetector.OnGestureListener by listener {
            override fun onHold(event: ButtonEvent, precedingTaps: Int) {
                listener.onHold(event, precedingTaps)
                if (event.eventTime - event.downTime >= 3000) detector.cancel()
            }
        }, clock)
        send(DOWN, 100)
        send(HELD, 100, 550)
        send(HELD, 100, 1550)
        send(HELD, 100, 3100)
        send(UP, 100, 3200)
        assertEquals(listOf("long:0", "held:0", "held:0"), gestures)
        assertEquals(1, cancellations)
    }

    @Test fun alreadyDispatchedTimerCannotConfirmOrClearNextTap() {
        tap(100, 150)
        val stale = clock.pendingTask()
        detector.cancel()
        tap(200, 250)
        clock.advance(900)
        stale.run()
        assertEquals(listOf("tap", "tap"), gestures)
        clock.advance(1000)
        assertEquals(listOf("tap", "tap", "confirmed"), gestures)
    }

    @Test fun manualCancellationRevokesPendingConfirmationAndAllowsFreshTap() {
        tap(100, 150)
        detector.cancel()
        tap(200, 250)
        clock.advance(900)
        assertEquals(listOf("tap", "tap"), gestures)
        clock.advance(1000)
        assertEquals(listOf("tap", "tap", "confirmed"), gestures)
    }

    @Test fun cancelledHoldCannotFinishOnLateUp() {
        send(DOWN, 100)
        send(HELD, 100, 550)
        send(CANCEL, 100, 600)
        assertEquals(1, cancellations)
        send(UP, 100, 650)
        clock.advance(5000)
        assertEquals(listOf("long:0"), gestures)
    }

    @Test fun lostRenewalsCannotResumeHoldOrFinalizeIt() {
        send(DOWN, 100)
        send(HELD, 100, 550)
        assertFalse(send(HELD, 100, 3050))
        assertFalse(send(UP, 100, 3100))
        assertEquals(listOf("long:0"), gestures)
        assertEquals(1, cancellations)
    }

    @Test fun staleFirstSampleRevokesProvisionalTap() {
        tap(100, 150)
        send(DOWN, 200)
        clock.advance(1001)
        assertFalse(detector.onButtonEvent(ButtonEvent(HELD, 200, 650, 1)))
        clock.advance(3000)
        assertEquals(listOf("tap"), gestures)
        assertEquals(1, cancellations)
    }

    @Test fun sessionChangeCannotCompleteAnEarlierPress() {
        send(DOWN, 100)
        send(HELD, 100, 550, session = 2)
        send(UP, 100, 600, session = 2)
        clock.advance(5000)
        assertTrue(gestures.isEmpty())
    }

    @Test fun rejectingDownSuppressesBothTapsAndHolds() {
        accept = false
        assertFalse(send(DOWN, 100))
        send(UP, 100, 150)
        assertFalse(send(DOWN, 1000))
        send(HELD, 1000, 1450)
        send(UP, 1000, 1500)
        clock.advance(5000)
        assertTrue(gestures.isEmpty())
    }

    @Test fun missingReleaseCancelsWithoutAnyMoreEvents() {
        tap(100, 150)
        send(DOWN, 200)
        send(HELD, 200, 650)
        val oldExpiry = clock.pendingTask()
        send(HELD, 200, 1650)
        oldExpiry.run()
        clock.advance(4149)
        assertEquals(0, cancellations)
        clock.advance(4150)
        assertEquals(1, cancellations)
        assertFalse(send(UP, 200, 4200))
        assertEquals(listOf("tap", "long:1", "held:1"), gestures)
        assertEquals(1, cancellations)
    }

    @Test fun configurationCannotClaimAContinuationOutsideTheSystemPowerWindow() {
        assertThrows(IllegalArgumentException::class.java) {
            ButtonGestureDetector.Configuration(multiTapTimeout = 351)
        }
        assertThrows(IllegalArgumentException::class.java) {
            ButtonGestureDetector.Configuration(tapTimeout = 351)
        }
    }
}
