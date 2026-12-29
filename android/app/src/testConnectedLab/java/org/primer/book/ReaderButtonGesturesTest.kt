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

    private data class Voice(val phase: String, val firstUp: Long, val event: ButtonEvent)

    private val clock = Clock()
    private var session = 1L
    private var eligible = true
    private val prepared = mutableListOf<ButtonEvent>()
    private val advances = mutableListOf<ButtonEvent>()
    private val resets = mutableListOf<ButtonEvent>()
    private val speech = mutableListOf<Voice>()
    private var cancellations = 0
    private val reader = ReaderButtonGestures(
        clock,
        preparePage = { release ->
            prepared.add(release)
            if (eligible) ({ advances += release }) else null
        },
        newStory = { resets.add(it) },
        voice = { phase, first, event -> speech.add(Voice(phase, first, event)) },
        cancelSpeech = { cancellations++ }
    )

    private fun send(action: ButtonEvent.Action, down: Long, at: Long = down, now: Long = at): ButtonEvent {
        clock.advance(now)
        return ButtonEvent(action, down, at, session).also { reader.detector.onButtonEvent(it) }
    }

    private fun tap(down: Long): ButtonEvent {
        send(DOWN, down)
        return send(UP, down, down + 50)
    }

    private fun noTurn() {
        assertTrue(advances.isEmpty())
        assertTrue(resets.isEmpty())
    }

    @Test fun singlePreparesAtReleaseAndAdvancesExactlyOnceAtConfirmation() {
        val up = tap(100)
        val callback = clock.queued()
        assertEquals(listOf(up), prepared)
        clock.advance(899)
        noTurn()
        clock.advance(900)
        callback.run()
        assertEquals(listOf(up), advances)
        assertTrue(speech.isEmpty() && resets.isEmpty())
    }

    @Test fun doubleCancelsThePageAndClosesVoiceArmingWithoutStartingCapture() {
        val first = tap(100)
        val stale = clock.queued()
        val down = send(DOWN, 500)
        val up = send(UP, 500, 850, now = 1000)
        stale.run()
        clock.advance(2000)
        assertEquals(listOf(first), prepared)
        assertEquals(listOf(Voice("down", 150, down), Voice("click", 150, up)), speech)
        noTurn()
    }

    @Test fun tripleResetsOnlyAtThirdReleaseAndIgnoresRapidFourthTap() {
        tap(100)
        tap(200)
        send(DOWN, 300)
        noTurn()
        val third = send(UP, 300, 350)
        assertEquals(listOf(third), resets)
        tap(400)
        clock.advance(2000)
        assertEquals(listOf(third), resets)
        assertEquals(listOf("down", "click"), speech.map { it.phase })
        assertTrue(advances.isEmpty())
    }

    @Test fun unavailablePageStillAllowsAnExplicitTripleReset() {
        eligible = false
        val first = tap(100)
        tap(200)
        val third = tap(300)
        clock.advance(2000)
        assertEquals(listOf(first), prepared)
        assertEquals(listOf(third), resets)
        assertTrue(advances.isEmpty())
    }

    @Test fun ineligibleSingleCannotAdvanceLaterWhenPageBecomesAvailable() {
        eligible = false
        tap(100)
        eligible = true
        clock.advance(900)
        noTurn()
        val next = tap(1000)
        clock.advance(2000)
        assertEquals(listOf(next), advances)
    }

    @Test fun secondHoldOnlyTalksEvenWhenTheDelayedSingleWouldHaveFired() {
        tap(100)
        val down = send(DOWN, 500)
        clock.advance(949)
        noTurn()
        assertEquals(listOf(Voice("down", 150, down)), speech)
        val first = send(HELD, 500, 950, now = 1050)
        val sample = send(HELD, 500, 1500)
        val long = send(HELD, 500, 3500)
        noTurn()
        val up = send(UP, 500, 3600)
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
        tap(1100)
        send(DOWN, 1200)
        send(HELD, 1200, 1650)
        send(UP, 1200, 1800)
        clock.advance(3000)
        assertEquals(listOf("down", "click"), speech.map { it.phase })
        noTurn()
    }

    @Test fun staleSecondDownCancelsInsteadOfFallingThroughToSingle() {
        tap(100)
        send(DOWN, 300, now = 651)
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
        clock.advance(1100)
        assertEquals(listOf(next), advances)
    }

    @Test fun focusChangeDiscardsLiveSpeechAndKeepsTheFirstNewClick() {
        tap(100)
        send(DOWN, 200)
        send(HELD, 200, 650)
        session = 700
        send(UP, 200, 750)
        assertEquals(1, cancellations)
        assertEquals(listOf("down", "start"), speech.map { it.phase })
        noTurn()
        val fresh = tap(800)
        clock.advance(1600)
        assertEquals(listOf(fresh), advances)
        assertTrue(resets.isEmpty())
    }

    @Test fun explicitCancellationWhileTalkingCannotFinalizeOnLateUp() {
        tap(100)
        send(DOWN, 200)
        send(HELD, 200, 650)
        send(CANCEL, 200, 700)
        send(UP, 200, 800)
        clock.advance(2000)
        assertEquals(1, cancellations)
        assertEquals(listOf("down", "start"), speech.map { it.phase })
        noTurn()
    }

    @Test fun policyTraceTalksPastPowerDeadlineThenAcceptsANormalClick() {
        // The host policy harness compares this resource against events from the real patch.
        val trace = requireNotNull(javaClass.getResourceAsStream("/side-button.events"))
        trace.bufferedReader().useLines { lines ->
            lines.forEach { line ->
                val (phase, down, at) = line.split(':')
                clock.advance(at.toLong())
                val event = ButtonEvent.from(phase, down.toLong(), at.toLong(), session)
                assertTrue(line, reader.detector.onButtonEvent(event))
            }
        }
        assertEquals(listOf("down", "start") + List(10) { "held" } + "finish", speech.map { it.phase })
        assertEquals(11400L, speech.last().event.run { eventTime - downTime })
        noTurn()
        clock.advance(16000)
        assertEquals(listOf(15100L), advances.map { it.eventTime })
        assertEquals(0, cancellations)
    }
}
