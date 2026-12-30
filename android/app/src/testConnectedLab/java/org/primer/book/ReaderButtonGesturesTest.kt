package org.primer.book

import org.junit.Assert.*
import org.junit.Test
import primer.ButtonEvent
import primer.ButtonEvent.Action.*
import primer.ButtonGestureDetector

/** Exercise the reader callbacks through physical button events, including delayed delivery. */
class ReaderButtonGesturesTest {
    private class Clock : ButtonGestureDetector.Scheduler {
        private var now = 0L
        private val tasks = mutableMapOf<Runnable, Long>()
        override fun uptimeMillis() = now
        override fun postAtTime(task: Runnable, uptimeMillis: Long) { tasks[task] = uptimeMillis }
        override fun removeCallbacks(task: Runnable) { tasks.remove(task) }
        fun queued() = tasks.keys.single()
        fun advance(to: Long) {
            require(to >= now)
            while (true) {
                val next = tasks.minByOrNull { it.value } ?: break
                if (next.value > to) break
                now = next.value
                tasks.remove(next.key)
                next.key.run()
            }
            now = to
        }
    }

    private data class Voice(val phase: String, val anchor: Long, val event: ButtonEvent)

    private val clock = Clock()
    private var session = 1L
    private var protocol = PrimerLink.Protocol.LINKED
    private var eligible = true
    private val prepared = mutableListOf<ButtonEvent>()
    private val advances = mutableListOf<ButtonEvent>()
    private val resets = mutableListOf<ButtonEvent>()
    private val speech = mutableListOf<Voice>()
    private val armed = mutableListOf<Long>()
    private var cancellations = 0
    private val reader = ReaderButtonGestures(
        clock,
        preparePage = { release ->
            prepared.add(release)
            if (eligible) ({ advances += release }) else null
        },
        newStory = { resets.add(it) },
        voice = { phase, first, event -> speech.add(Voice(phase, first, event)) },
        cancelSpeech = { cancellations++ },
        protocol = { protocol },
        armSpeech = { at, _ -> armed.add(at) }
    )

    private fun send(action: ButtonEvent.Action, down: Long, at: Long = down, now: Long = at,
                     previous: Long = -1, until: Long = -1): ButtonEvent {
        clock.advance(now)
        return ButtonEvent(action, down, at, session, previous, until).also { reader.detector.onButtonEvent(it) }
    }

    private fun tap(down: Long, previous: Long = -1): ButtonEvent {
        send(DOWN, down, previous = previous)
        return send(UP, down, down + 50, previous = previous, until = down + 400)
    }

    private fun noTurn() {
        assertTrue(advances.isEmpty())
        assertTrue(resets.isEmpty())
    }

    private fun policy(speech: Int, power: Int, sleep: Int = 0, consume: Int = 0) =
        checkNotNull(PrimerLink.Protocol.parse(
            "250,350,50,300,200,300,500,5000,1200,0,200,1100,600,$speech,$power,$sleep,$consume"))

    @Test fun eachHoldUsesItsOwnPredecessorAndOnlySpeechCanListen() {
        var start = 100L
        for (talk in 1..3) for (power in 1..3) {
            if (talk == power) continue
            protocol = policy(talk, power)
            for (press in 1..3) {
                armed.clear()
                speech.clear()
                var previous = -1L
                repeat(press - 1) {
                    tap(start, previous)
                    previous = start
                    start += 100
                }
                send(DOWN, start, previous = previous)
                send(HELD, start, start + 300, previous = previous)
                send(UP, start, start + 350, previous = previous)
                if (press == talk) {
                    val anchor = if (press == 1) start else start - 50
                    assertEquals(listOf(anchor), armed)
                    assertEquals(listOf("down", "start", "finish"), speech.map { it.phase })
                    assertTrue(speech.all { it.anchor == anchor })
                } else assertTrue(speech.none { it.phase == "start" || it.phase == "finish" })
                noTurn()
                start += 1000
            }
        }
    }

    @Test fun reservedTapNeverCommitsEvenWhenAnUpArrivesBeforeCancellation() {
        for ((index, assignment) in listOf(policy(1, 2, sleep = 2), policy(2, 1, consume = 2),
            policy(1, 3, sleep = 3), policy(3, 2, consume = 3)).withIndex()) {
            protocol = assignment
            val down = index * 1000L + 100
            tap(down)
            tap(down + 100, down)
            tap(down + 200, down + 100)
            send(CONFIRM, down + 200, down + 650, previous = down + 100)
            noTurn()
        }
        assertEquals(4, cancellations)
        assertTrue(speech.none { it.phase == "start" })
    }

    @Test fun assignedThirdHoldLeavesShortDoubleQuietAndTripleStillResets() {
        protocol = policy(3, 2)
        tap(100)
        tap(200, 100)
        send(CONFIRM, 200, 650, previous = 100)
        assertEquals(listOf(250L), armed)
        assertEquals(1, cancellations)
        assertTrue(speech.isEmpty())
        noTurn()
        tap(700)
        tap(800, 700)
        val triple = tap(900, 800)
        assertEquals(listOf("down", "click"), speech.map { it.phase })
        assertEquals(listOf(triple), resets)
        assertTrue(advances.isEmpty())
    }

    @Test fun singlePreparesAtReleaseAndAdvancesExactlyOnceAtOsConfirmation() {
        val up = tap(100)
        val callback = clock.queued()
        assertEquals(listOf(up), prepared)
        clock.advance(549)
        noTurn()
        send(CONFIRM, 100, 550)
        callback.run()
        assertEquals(listOf(up), advances)
        assertTrue(speech.isEmpty() && resets.isEmpty())
    }

    @Test fun batchedCancelAndNewPressAcceptOnlyTheFreshClick() {
        tap(100)
        send(CANCEL, 100, 475, now = 550)
        send(DOWN, 500, now = 550)
        send(CANCEL, 100, 475, now = 550)
        val fresh = send(UP, 500, 550, until = 900)
        send(CONFIRM, 500, 950)
        assertEquals(1, cancellations)
        assertEquals(listOf(fresh), advances)
        assertTrue(speech.isEmpty())
    }

    @Test fun stalledHandlerCannotAdvanceWithoutOsConfirmation() {
        tap(100)
        clock.advance(2000)
        noTurn()
        send(CONFIRM, 100, 550, now = 2000)
        noTurn()
        assertTrue(speech.isEmpty())
    }

    @Test fun doubleCancelsThePageAndClosesVoiceArmingWithoutStartingCapture() {
        val first = tap(100)
        val stale = clock.queued()
        val down = send(DOWN, 500, previous = 100)
        val up = send(UP, 500, 850, now = 1000, previous = 100, until = 1200)
        stale.run()
        clock.advance(2000)
        assertEquals(listOf(first), prepared)
        assertEquals(listOf(Voice("down", 150, down), Voice("click", 150, up)), speech)
        noTurn()
    }

    @Test fun tripleResetsOnlyAtThirdReleaseAndIgnoresRapidFourthTap() {
        tap(100)
        tap(200, previous = 100)
        send(DOWN, 300, previous = 200)
        noTurn()
        val third = send(UP, 300, 350, previous = 200, until = 700)
        assertEquals(listOf(third), resets)
        tap(400, previous = 300)
        clock.advance(2000)
        assertEquals(listOf(third), resets)
        assertEquals(listOf("down", "click"), speech.map { it.phase })
        assertTrue(advances.isEmpty())
    }

    @Test fun unavailablePageStillAllowsAnExplicitTripleReset() {
        eligible = false
        val first = tap(100)
        tap(200, previous = 100)
        val third = tap(300, previous = 200)
        clock.advance(2000)
        assertEquals(listOf(first), prepared)
        assertEquals(listOf(third), resets)
        assertTrue(advances.isEmpty())
    }

    @Test fun ineligibleSingleCannotAdvanceLaterWhenPageBecomesAvailable() {
        eligible = false
        tap(100)
        eligible = true
        send(CONFIRM, 100, 550)
        noTurn()
        val next = tap(1000)
        send(CONFIRM, 1000, 1450)
        assertEquals(listOf(next), advances)
    }

    @Test fun secondHoldOnlyTalksEvenWhenTheDelayedSingleWouldHaveFired() {
        tap(100)
        val down = send(DOWN, 500, previous = 100)
        clock.advance(949)
        noTurn()
        assertEquals(listOf(Voice("down", 150, down)), speech)
        val first = send(HELD, 500, 950, now = 1050, previous = 100)
        val sample = send(HELD, 500, 1500, previous = 100)
        val long = send(HELD, 500, 3500, previous = 100)
        noTurn()
        val up = send(UP, 500, 3600, previous = 100)
        clock.advance(5000)
        assertEquals(listOf(Voice("down", 150, down), Voice("start", 150, first),
            Voice("held", 150, sample), Voice("held", 150, long), Voice("finish", 150, up)), speech)
        noTurn()
    }

    @Test fun firstOrThirdHoldCannotStartSpeechOrReset() {
        send(DOWN, 100)
        send(HELD, 100, 550)
        send(UP, 100, 600)
        assertTrue(speech.isEmpty() && prepared.isEmpty())
        tap(1000)
        tap(1100, previous = 1000)
        send(DOWN, 1200, previous = 1100)
        send(HELD, 1200, 1650, previous = 1100)
        send(UP, 1200, 1800, previous = 1100)
        clock.advance(3000)
        assertEquals(listOf("down", "click"), speech.map { it.phase })
        noTurn()
    }

    @Test fun staleSecondDownCancelsInsteadOfFallingThroughToSingle() {
        tap(100)
        send(DOWN, 300, now = 651, previous = 100)
        clock.advance(1000)
        assertEquals(1, cancellations)
        assertTrue(speech.isEmpty())
        noTurn()
    }

    @Test fun visitCancellationInvalidatesEvenADequeuedConfirmation() {
        tap(100)
        val late = clock.queued()
        reader.detector.cancel()
        reader.detector.cancel()
        val next = tap(300)
        late.run()
        noTurn()
        assertEquals(1, cancellations)
        send(CONFIRM, 300, 750)
        assertEquals(listOf(next), advances)
    }

    @Test fun focusChangeDiscardsLiveSpeechAndKeepsTheFirstNewClick() {
        tap(100)
        send(DOWN, 200, previous = 100)
        send(HELD, 200, 650, previous = 100)
        session = 700
        send(UP, 200, 750, previous = 100)
        assertEquals(1, cancellations)
        assertEquals(listOf("down", "start"), speech.map { it.phase })
        noTurn()
        val fresh = tap(800)
        send(CONFIRM, 800, 1250)
        assertEquals(listOf(fresh), advances)
        assertTrue(resets.isEmpty())
    }

    @Test fun explicitCancellationWhileTalkingCannotFinalizeOnLateUp() {
        tap(100)
        send(DOWN, 200, previous = 100)
        send(HELD, 200, 650, previous = 100)
        send(CANCEL, 200, 700, previous = 100)
        send(UP, 200, 800, previous = 100)
        clock.advance(2000)
        assertEquals(1, cancellations)
        assertEquals(listOf("down", "start"), speech.map { it.phase })
        noTurn()
    }

    @Test fun freshPressInTheOldWindowStartsANewSingleWithoutArmingVoice() {
        val first = tap(100)
        val fresh = tap(200)
        send(CONFIRM, 100, 550)
        noTurn()
        send(CONFIRM, 200, 650)
        assertEquals(listOf(first, fresh), prepared)
        assertEquals(listOf(fresh), advances)
        assertTrue(speech.isEmpty())
    }

    @Test fun wrongPredecessorCannotArmSpeechOrAdvanceThePage() {
        tap(100)
        send(DOWN, 200, previous = 99)
        send(HELD, 200, 650, previous = 99)
        send(UP, 200, 700, previous = 99)
        clock.advance(2000)
        assertTrue(speech.isEmpty())
        noTurn()
    }

    @Test fun focusChangeCannotCarryAContinuationIntoTheNextSession() {
        tap(100)
        session = 160
        send(DOWN, 200, previous = 100)
        send(HELD, 200, 650, previous = 100)
        clock.advance(3000)
        assertTrue(speech.isEmpty())
        noTurn()
    }

    @Test fun policyTraceTalksPastPowerDeadlineThenAcceptsANormalClick() {
        // The host policy harness compares this resource against events from the real patch.
        val trace = requireNotNull(javaClass.getResourceAsStream("/side-button.events"))
        trace.bufferedReader().useLines { lines ->
            lines.forEach { line ->
                val fields = line.split(':')
                assertEquals(line, 5, fields.size)
                val (phase, down, at, previous, until) = fields
                clock.advance(at.toLong())
                if (phase == "confirm") noTurn()
                val event = ButtonEvent.from(phase, down.toLong(), at.toLong(), session,
                    previous.toLong(), until.toLong())
                assertTrue(line, reader.detector.onButtonEvent(event))
            }
        }
        assertEquals(listOf("down", "start") + List(10) { "held" } + "finish", speech.map { it.phase })
        assertEquals(11400L, speech.last().event.run { eventTime - downTime })
        assertTrue(resets.isEmpty())
        clock.advance(16000)
        assertEquals(listOf(15100L), advances.map { it.eventTime })
        assertEquals(0, cancellations)
    }

    @Test fun directHoldPinsFreshDownAndReleasesSpeechPastShutdownDeadline() {
        protocol = PrimerLink.Protocol.DIRECT
        send(DOWN, 100)
        assertEquals(listOf("down"), speech.map { it.phase })
        for (at in 550L..11550L step 1000) send(HELD, 100, at)
        send(UP, 100, 12200)
        assertEquals(listOf("down", "start") + List(11) { "held" } + "finish", speech.map { it.phase })
        assertTrue(speech.all { it.anchor == 100L })
        noTurn()
        val up = tap(15000)
        send(CONFIRM, 15000, 15500)
        assertEquals(listOf(up), advances)
    }

    @Test fun shutdownConsumesPendingTapAndNeverTalksEvenOnAnEarlyRelease() {
        protocol = PrimerLink.Protocol.DIRECT
        tap(100)
        val late = clock.queued()
        send(DOWN, 200, previous = 100)
        send(CONFIRM, 100, 550)
        late.run()
        for (at in 650L..9650L step 1000) send(HELD, 200, at, previous = 100)
        send(UP, 200, 10199, previous = 100)
        assertEquals(listOf("down", "click"), speech.map { it.phase })
        noTurn()
        val up = tap(12000)
        send(CONFIRM, 12000, 12500)
        assertEquals(listOf(up), advances)
    }

    @Test fun directModeRejectsOrphanShutdownAndStillResetsOnThreeReleases() {
        protocol = PrimerLink.Protocol.DIRECT
        send(DOWN, 200, previous = 100)
        send(HELD, 200, 650, previous = 100)
        send(UP, 200, 700, previous = 100)
        assertTrue(speech.isEmpty())
        tap(1000)
        tap(1100, previous = 1000)
        val up = tap(1200, previous = 1100)
        assertEquals(listOf(up), resets)
        assertTrue(advances.isEmpty())
        assertEquals(listOf("down", "click"), speech.map { it.phase })
    }

    @Test fun directHoldCannotSurviveCancellationOrAMissingPhysicalSample() {
        protocol = PrimerLink.Protocol.DIRECT
        send(DOWN, 100)
        send(HELD, 100, 550)
        clock.advance(3050)
        send(UP, 100, 3051)
        send(DOWN, 4000)
        send(HELD, 4000, 4450)
        session = 4500
        send(UP, 4000, 4600)
        assertEquals(2, cancellations)
        assertEquals(listOf("down", "start", "down", "start"), speech.map { it.phase })
        noTurn()
    }

    @Test fun claimedSystemDoubleCancelsReaderTripleEvenWithLateUpAndConfirm() {
        for (mode in listOf(PrimerLink.Protocol.LINKED, PrimerLink.Protocol.DIRECT)) {
            protocol = mode
            val start = if (mode == PrimerLink.Protocol.LINKED) 100L else 2000L
            tap(start)
            val single = clock.queued()
            tap(start + 100, previous = start)
            val double = clock.queued()
            send(CANCEL, start + 100, start + 160, previous = start)
            tap(start + 200, previous = start + 100)
            single.run()
            double.run()
            send(CONFIRM, start + 100, start + 550, previous = start)
            noTurn()
        }
        assertEquals(2, cancellations)
        assertTrue(speech.none { it.phase == "start" })
        val up = tap(3000)
        send(CONFIRM, 3000, 3450)
        assertEquals(listOf(up), advances)
    }

    @Test fun systemCanClaimBeforeDeliveringSecondDown() {
        protocol = PrimerLink.Protocol.DIRECT
        tap(100)
        send(CANCEL, 200, 240, previous = 100)
        send(DOWN, 200, now = 250)
        send(HELD, 200, 650)
        send(UP, 200, 700)
        noTurn()
        assertEquals(1, cancellations)
        assertEquals(listOf("down", "click"), speech.map { it.phase })
    }

    @Test fun overlapCanceledBeforeOrAfterShortReleaseNeverPurchasesAPage() {
        protocol = PrimerLink.Protocol.DIRECT
        send(DOWN, 100)
        reader.suppressSideTap()
        send(UP, 100, 300, until = 650)
        send(CONFIRM, 100, 700)
        tap(1000)
        reader.suppressSideTap()
        send(CONFIRM, 1000, 1450)
        noTurn()
        val up = tap(2000)
        send(CONFIRM, 2000, 2450)
        assertEquals(listOf(up), advances)
    }
}
