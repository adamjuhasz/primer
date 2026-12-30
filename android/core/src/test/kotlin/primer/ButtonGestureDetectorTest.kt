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
    private fun send(action: ButtonEvent.Action, down: Long, at: Long = down, session: Long = 1L,
                     previous: Long = -1, until: Long = -1): Boolean {
        clock.advance(at)
        return detector.onButtonEvent(ButtonEvent(action, down, at, session, previous, until))
    }
    private fun tap(down: Long, up: Long, previous: Long = -1, until: Long = up + 350) {
        send(DOWN, down, previous = previous)
        send(UP, down, up, previous = previous, until = until)
    }

    @Test fun singleIsProvisionalUntilOsConfirmation() {
        tap(100, 450)
        clock.advance(849)
        assertEquals(listOf("tap"), gestures)
        send(CONFIRM, 100, 850)
        assertEquals(listOf("tap", "confirmed"), gestures)
        clock.advance(5000)
        assertEquals(listOf("tap", "confirmed"), gestures)
    }

    @Test fun timingChangesOnlyAtFreshDownAndNeverResurrectsExpiredWork() {
        val custom = ButtonGestureDetector.Configuration(longPressTimeout = 300, firstSampleMs = 300,
            veryLongPressTimeout = 800, deliveryMs = 200, leaseMs = 1100, confirmExpiryMs = 600, quietMs = 100)
        var policy = custom
        detector = ButtonGestureDetector(listener, clock) { policy }
        tap(100, 150)
        policy = ButtonGestureDetector.Configuration()
        assertTrue(send(DOWN, 200, previous = 100))
        assertTrue(send(HELD, 200, 500, previous = 100))
        assertTrue(send(HELD, 200, 1000, previous = 100))
        assertEquals(listOf("tap", "long:1", "held:1", "very:1"), gestures)
        clock.advance(2099)
        assertEquals(0, cancellations)
        clock.advance(2100)
        assertEquals(1, cancellations)
        assertFalse(send(UP, 200, 2101, previous = 100))

        // A fresh press restores the older delivery and first-sample bounds.
        assertTrue(send(DOWN, 2200))
        assertFalse(send(HELD, 2200, 2500))
        policy = custom
        tap(3000, 3050)
        clock.advance(4000)
        assertEquals(3, cancellations)
        assertFalse(send(CONFIRM, 3000, 4000))
        clock.advance(4401)
        assertFalse(detector.onButtonEvent(ButtonEvent(DOWN, 4200, 4200, 1, -1, -1)))
        tap(4500, 4550)
        tap(4600, 4650, 4500)
        tap(4700, 4750, 4600)
        assertEquals(listOf(3), confirmedCounts)
        policy = ButtonGestureDetector.Configuration()
        assertFalse(send(DOWN, 4849))
        assertTrue(send(DOWN, 4850))
    }

    @Test fun disablingMultiTapCannotBypassOsConfirmation() {
        detector = ButtonGestureDetector(listener, clock, ButtonGestureDetector.Configuration(maxTapCount = 1))
        tap(100, 150)
        assertEquals(listOf("tap"), gestures)
        assertFalse(send(DOWN, 200, previous = 100))
        assertFalse(send(CONFIRM, 100, 550))
        tap(1000, 1050)
        assertEquals(listOf("tap", "tap"), gestures)
        assertTrue(send(CONFIRM, 1000, 1450))
        assertEquals(listOf("tap", "tap", "confirmed"), gestures)
    }

    @Test fun fullGapAndFullShortPressStillCountAsATap() {
        tap(100, 150)
        tap(500, 850, previous = 100)
        tap(1200, 1550, previous = 500)
        assertEquals(listOf(3), confirmedCounts)
        clock.advance(3000)
        assertEquals(listOf("tap", "multi:2", "multi:3"), gestures)
        assertEquals(listOf(3), confirmedCounts)
    }

    @Test fun doubleWaitsForPotentialThirdPress() {
        tap(100, 150)
        tap(200, 250, previous = 100)
        clock.advance(649)
        assertTrue(confirmedCounts.isEmpty())
        send(CONFIRM, 200, 650, previous = 100)
        assertEquals(listOf(2), confirmedCounts)
        assertEquals(listOf("tap", "multi:2"), gestures)
    }

    @Test fun delayedInRangeDownStillReplacesPendingSingle() {
        tap(100, 150)
        clock.advance(850)
        assertTrue(detector.onButtonEvent(ButtonEvent(DOWN, 500, 500, 1, 100, -1)))
        assertTrue(detector.onButtonEvent(ButtonEvent(UP, 500, 550, 1, 100, 900)))
        send(CONFIRM, 500, 950, previous = 100)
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
        tap(1285, 1449, previous = 1000)
        tap(1528, 1696, previous = 1285)
        tap(1750, 1800, previous = 1528)
        clock.advance(3000)
        assertEquals(listOf("multi:2", "multi:3"), gestures.filter { it.startsWith("multi:") })
    }

    @Test fun secondDownCancelsSingleBeforeFirstPhysicalHoldSample() {
        tap(100, 150)
        send(DOWN, 500, previous = 100)
        clock.advance(949)
        assertEquals(listOf("tap"), gestures)
        send(HELD, 500, 950, previous = 100)
        send(HELD, 500, 1500, previous = 100)
        send(UP, 500, 1550, previous = 100)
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
        tap(100, 451, until = -1)
        tap(1000, 1800, until = -1)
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
        clock.advance(1600)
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
        clock.advance(650)
        stale.run()
        assertEquals(listOf("tap", "tap"), gestures)
        send(CONFIRM, 200, 700)
        assertEquals(listOf("tap", "tap", "confirmed"), gestures)
    }

    @Test fun manualCancellationRevokesPendingConfirmationAndAllowsFreshTap() {
        tap(100, 150)
        detector.cancel()
        tap(200, 250)
        clock.advance(649)
        assertEquals(listOf("tap", "tap"), gestures)
        send(CONFIRM, 200, 650)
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
        send(DOWN, 200, previous = 100)
        clock.advance(1001)
        assertFalse(detector.onButtonEvent(ButtonEvent(HELD, 200, 650, 1, 100, -1)))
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
        send(UP, 100, 150, until = 500)
        assertFalse(send(DOWN, 1000))
        send(HELD, 1000, 1450)
        send(UP, 1000, 1500)
        clock.advance(5000)
        assertTrue(gestures.isEmpty())
    }

    @Test fun missingReleaseCancelsWithoutAnyMoreEvents() {
        tap(100, 150)
        send(DOWN, 200, previous = 100)
        send(HELD, 200, 650, previous = 100)
        val oldExpiry = clock.pendingTask()
        send(HELD, 200, 1650, previous = 100)
        oldExpiry.run()
        clock.advance(4149)
        assertEquals(0, cancellations)
        clock.advance(4150)
        assertEquals(1, cancellations)
        assertFalse(send(UP, 200, 4200, previous = 100))
        assertEquals(listOf("tap", "long:1", "held:1"), gestures)
        assertEquals(1, cancellations)
    }

    @Test fun osWindowControlsBothContinuationAndConfirmation() {
        tap(100, 150, until = 750)
        tap(750, 800, previous = 100, until = 900)
        clock.advance(949)
        assertTrue(confirmedCounts.isEmpty())
        send(CONFIRM, 750, 950, previous = 100)
        assertEquals(listOf(2), confirmedCounts)
        assertEquals(listOf("tap", "multi:2"), gestures)
    }

    @Test fun freshDownCancelsPendingTapEvenInsideTheWindow() {
        tap(100, 150)
        tap(200, 250)
        assertEquals(1, cancellations)
        clock.advance(649)
        assertEquals(listOf("tap", "tap"), gestures)
        send(CONFIRM, 200, 650)
        assertEquals(listOf("tap", "tap", "confirmed"), gestures)
    }

    @Test fun invalidLinksRevokeThePendingConfirmation() {
        for ((gap, link) in listOf(0L to 0L, 101L to 0L, 50L to -1L)) {
            val down = clock.uptimeMillis() + 100
            val up = down + 50
            tap(down, up, until = up + 100)
            assertFalse(send(DOWN, up + gap, previous = down + link))
            clock.advance(up + 1000)
        }
        assertEquals(listOf("tap", "tap", "tap"), gestures)
        assertTrue(confirmedCounts.isEmpty())
    }

    @Test fun canceledOrExpiredPredecessorCannotBeReplayed() {
        tap(100, 150)
        detector.cancel()
        assertFalse(send(DOWN, 200, previous = 100))
        tap(300, 350)
        send(CONFIRM, 300, 750)
        assertFalse(send(DOWN, 1200, previous = 300))
        assertEquals(listOf("tap", "tap", "confirmed"), gestures)
    }

    @Test fun thirdDownMustNameTheSecondDownAndCannotReplayTheFirst() {
        tap(100, 150)
        tap(200, 250, previous = 100)
        assertFalse(send(DOWN, 300, previous = 100))
        clock.advance(2000)
        assertEquals(listOf("tap", "multi:2"), gestures)
        assertTrue(confirmedCounts.isEmpty())
    }

    @Test fun missingConfirmationExpiresWithoutAdvancing() {
        tap(100, 150)
        clock.advance(1499)
        assertEquals(0, cancellations)
        clock.advance(1500)
        assertEquals(1, cancellations)
        assertFalse(send(CONFIRM, 100, 1501))
        assertEquals(listOf("tap"), gestures)
    }

    @Test fun staleConfirmationCannotClearTheNewerTap() {
        tap(100, 150)
        tap(200, 250)
        assertFalse(send(CONFIRM, 100, 550))
        assertTrue(send(CONFIRM, 200, 650))
        assertFalse(send(CONFIRM, 200, 651))
        assertEquals(listOf("tap", "tap", "confirmed"), gestures)
    }

    @Test fun confirmationMustFollowTheWindowAndMatchTheLink() {
        tap(100, 150)
        tap(200, 250, previous = 100)
        assertFalse(send(CONFIRM, 200, 650))
        clock.advance(2000)
        tap(2100, 2150)
        assertFalse(send(CONFIRM, 2100, 2500))
        clock.advance(4000)
        tap(4100, 4150)
        assertFalse(send(CONFIRM, 4100, 4550, until = 4600))
        clock.advance(6000)
        assertEquals(listOf("tap", "multi:2", "tap", "tap"), gestures)
        assertTrue(confirmedCounts.isEmpty())
    }

    @Test fun wrongCookieOrDelayedConfirmationCannotAdvanceOrInvalidateTheCurrentPress() {
        tap(100, 150)
        assertFalse(send(CONFIRM, 100, 550, session = 2))
        clock.advance(901)
        assertFalse(detector.onButtonEvent(ButtonEvent(CONFIRM, 100, 550, 1, -1, -1)))
        assertEquals(listOf("tap"), gestures)
        assertTrue(send(CONFIRM, 100, 950))
        assertEquals(listOf("tap", "confirmed"), gestures)
    }

    @Test fun staleConfirmationDuringAContinuationCannotAdvanceOrInterruptTheHold() {
        tap(100, 150)
        send(DOWN, 200, previous = 100)
        assertFalse(send(CONFIRM, 100, 550))
        assertTrue(send(HELD, 200, 650, previous = 100))
        assertFalse(send(UP, 200, 700, previous = 100, until = 1050))
        clock.advance(3000)
        assertEquals(listOf("tap", "long:1"), gestures)
        assertEquals(1, cancellations)
    }

    @Test fun shortDurationAloneCannotAuthorizeATap() {
        send(DOWN, 100)
        assertFalse(send(UP, 100, 150))
        clock.advance(2000)
        assertTrue(gestures.isEmpty())
    }

    @Test fun invalidPhaseMetadataCannotConfirmOrStartAHold() {
        for (event in listOf(
            ButtonEvent(DOWN, 200, 200, 1, 100, 550),
            ButtonEvent(HELD, 200, 650, 1, -1, -1),
            ButtonEvent(HELD, 200, 650, 1, 100, 900),
            ButtonEvent(UP, 200, 250, 1, -1, 600),
            ButtonEvent(UP, 200, 250, 1, 100, 250),
            ButtonEvent(UP, 200, 250, 1, 100, 2251),
            ButtonEvent(UP, 200, 250, 1, 100, Long.MAX_VALUE)
        )) {
            val localClock = Clock()
            val keys = ButtonGestureDetector(listener, localClock)
            localClock.advance(100)
            keys.onButtonEvent(ButtonEvent(DOWN, 100, 100, 1, -1, -1))
            localClock.advance(150)
            keys.onButtonEvent(ButtonEvent(UP, 100, 150, 1, -1, 500))
            if (event.action != DOWN) {
                localClock.advance(200)
                assertTrue(keys.onButtonEvent(ButtonEvent(DOWN, 200, 200, 1, 100, -1)))
            }
            localClock.advance(event.eventTime)
            assertFalse(keys.onButtonEvent(event))
            localClock.advance(3000)
        }
        assertTrue(gestures.all { it == "tap" })
        assertTrue(confirmedCounts.isEmpty())
    }
}
