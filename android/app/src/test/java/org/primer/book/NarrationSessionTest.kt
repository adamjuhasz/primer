package org.primer.book

import org.junit.Assert.assertEquals
import org.junit.Test

class NarrationSessionTest {
    private class Fake : PageNarration {
        val played = mutableListOf<Int>()
        var releases = 0
        override var busy = false
        var finish = {}
        override fun play(page: Int, completed: () -> Unit) {
            played.add(page)
            busy = true
            val visit = played.size
            finish = {
                if (visit == played.size) busy = false
                completed()
            }
        }
        override fun stop() { busy = false }
        override fun release() { releases++ }
    }

    @Test fun naturalCompletionAdvancesOnceOnlyAfterTheSettledFrame() {
        val pages = mutableListOf<Int>()
        val session = NarrationSession { pages += it }
        val player = Fake()
        session.bind(player)
        for (index in 0 until 32) {
            session.visit(autoplay = true)
            session.drawn(index)
            assertEquals(index, player.played.size)
            session.present(index)
            session.drawn(index)
            session.drawn(index)
            assertEquals(index, pages.size)
            assertEquals(index + 1, player.played.size)
            player.finish()
            player.finish()
        }
        assertEquals((0 until 32).toList(), pages)
    }

    @Test fun aPreparedSecondSetDoesNotPlayUntilAnExplicitNewVisit() {
        val automatic = mutableListOf<Int>()
        val prompts = mutableListOf<Int>()
        val session = NarrationSession({ prompts += it }, { automatic += it })
        val player = Fake()
        session.bind(player)
        // Archive slots after a branch need not start at a multiple of eight.
        for (first in listOf(25, 33)) {
            for (slot in first..first + 7) {
                session.visit(autoplay = true)
                session.present(slot, lastInSet = slot == first + 7)
                session.drawn(slot)
                assertEquals(false, slot in prompts)
                player.finish()
                player.finish()
                session.drawn(slot)
                assertEquals(slot != first + 7, slot in automatic)
            }
            val played = player.played.toList()
            repeat(20) {
                session.present(first + 7, lastInSet = true)
                session.drawn(first + 7)
            }
            assertEquals(played, player.played)
            assertEquals(false, session.busy)
            assertEquals(first + 7, prompts.last())
        }
        assertEquals(listOf(32, 40), prompts)
        assertEquals(14, automatic.size)
    }

    @Test fun lastPageInHistoryOrInterruptedPlaybackNeverOpensAPrompt() {
        val player = Fake()
        val session = NarrationSession({ error("unexpected prompt") }, { error("unexpected advance") })
        session.bind(player)
        fun visit(auto: Boolean) {
            session.visit(auto)
            session.present(7, lastInSet = true)
            session.drawn(7)
        }
        visit(false)
        player.finish()
        visit(true)
        session.pauseAfterPage()
        player.finish()
        visit(true)
        val stale = player.finish
        session.stop()
        stale()
        visit(true)
        stale()
        session.bind(null)
        player.finish()
    }

    @Test fun staleCompletionFocusLossWheelPauseAndUnarmedVisitsStayOnPage() {
        val player = Fake()
        val session = NarrationSession { error("interrupted visit advanced") }
        session.bind(player)
        fun visit(auto: Boolean = true) {
            session.visit(auto)
            session.present(7)
            session.drawn(7)
        }
        visit()
        val previous = player.finish
        visit()
        previous()
        assertEquals(true, session.pauseAfterPage())
        assertEquals(false, session.pauseAfterPage())
        player.finish()
        visit()
        session.stop()
        player.finish()
        visit()
        session.bind(null)
        player.finish()
        session.bind(player)
        visit(false)
        player.finish()
    }

    @Test fun earlyTapsGiveOneQuietCueAndCompletionAcceptsTheNextTapImmediately() {
        val session = NarrationSession()
        val player = Fake()
        var cues = 0
        fun tap(now: Long) = session.hold(now) { cues++ }
        session.visit()
        assertEquals(false, tap(0)) // no player in offline editions
        session.bind(player)
        session.present(1)
        assertEquals(true, tap(10))
        session.drawn(1)
        repeat(1100) { assertEquals(true, tap(11L + it)) }
        assertEquals(1, cues)
        assertEquals(true, tap(1210))
        assertEquals(2, cues)
        player.busy = false // completion, missing file, error or timeout
        assertEquals(false, tap(1211))
        assertEquals(false, session.busy)
        assertEquals(2, cues)
        assertEquals(listOf(1), player.played)
    }

    @Test fun focusLossDuringPlaybackReleasesGateAndRedrawDoesNotRestoreIt() {
        val session = NarrationSession()
        val player = Fake()
        session.bind(player)
        session.visit()
        session.present(2)
        session.drawn(2)
        assertEquals(true, session.busy)
        session.stop()
        session.drawn(2)
        assertEquals(false, session.busy)
        assertEquals(false, player.busy)
        assertEquals(listOf(2), player.played)
    }

    @Test fun finalizingDefersTheTapWhereasRecordingCancelsOnceAndLeavesTheNextTapFree() {
        var finalizing = true
        var recording = true
        var cancels = 0
        var cues = 0
        val reader = object : ReaderLibrary {
            override fun pages() = null
            override fun exitToLauncher(activity: BookActivity) = false
            override fun deferVoiceTap(at: Long) = finalizing && at == 123L
            override fun cancelVoice(): Boolean {
                cancels++
                return recording.also { recording = false }
            }
        }
        fun tap() = reader.consumeVoiceTap(123L) { cues++ }
        assertEquals(true, tap())
        assertEquals(0, cancels)
        assertEquals(0, cues)
        finalizing = false
        assertEquals(true, tap())
        assertEquals(1, cancels)
        assertEquals(1, cues)
        assertEquals(false, tap())
        assertEquals(1, cues)
    }

    @Test fun onlyPresentedPagesPlayOncePerVisit() {
        val player = Fake()
        val session = NarrationSession()
        session.visit()
        session.bind(player)
        session.drawn(0) // placeholder
        session.present(0)
        session.drawn(1)
        assertEquals(emptyList<Int>(), player.played)
        session.drawn(0)
        session.present(0)
        session.drawn(0)
        for (page in listOf(1, 0)) {
            session.visit()
            session.present(page)
            session.drawn(page)
        }
        assertEquals(listOf(0, 1, 0), player.played)
    }

    @Test fun interruptionCancelsPendingDrawAndResumeDoesNotRearm() {
        val player = Fake()
        val session = NarrationSession()
        session.bind(player)
        session.visit()
        session.present(0)
        session.stop()
        session.drawn(0)
        session.present(0)
        session.drawn(0)
        assertEquals(emptyList<Int>(), player.played)
        session.bind(null)
        assertEquals(1, player.releases)
        val next = Fake()
        session.visit()
        session.bind(next)
        session.present(0)
        session.drawn(0)
        assertEquals(listOf(0), next.played)
    }
}
