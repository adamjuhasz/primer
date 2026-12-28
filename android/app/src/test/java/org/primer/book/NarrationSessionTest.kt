package org.primer.book

import org.junit.Assert.assertEquals
import org.junit.Test

class NarrationSessionTest {
    private class Fake : PageNarration {
        val played = mutableListOf<Int>()
        var releases = 0
        override fun play(page: Int) { played.add(page) }
        override fun stop() = Unit
        override fun release() { releases++ }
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
