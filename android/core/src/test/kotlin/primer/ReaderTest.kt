package primer

import kotlin.random.Random
import org.junit.Assert.*
import org.junit.Test

class ReaderTest {
    @Test fun onlyGrowingReadersFollowNonAdjacentArchiveSlots() {
        val reader = Reader(count = 8, index = 1, loaded = true, visible = true, ready = true)
        assertEquals(1, reader.reduce(Event.Follow(7)).index)
        val branch = reader.copy(growing = true)
        for (slot in listOf(-1, 1, 8, 9)) assertEquals(1, branch.reduce(Event.Follow(slot)).index)
        val next = branch.reduce(Event.Follow(7))
        assertEquals(7, next.index)
        assertFalse(next.ready)
        assertEquals(7, next.reduce(Event.Follow(1)).index)
        assertEquals(1, next.reduce(Event.DecodeSucceeded(7)).reduce(Event.ClockAdvance(101))
            .reduce(Event.Follow(1)).index)
    }

    @Test fun seededReplay() {
        var r = Reader().reduce(Event.Resume).reduce(Event.ImportCommitted(100))
        val random = Random(481)
        repeat(1000) {
            r = r.reduce(Event.ClockAdvance(random.nextLong(180))).reduce(Event.DecodeSucceeded(r.index))
            val old = r
            r = r.reduce(when (random.nextInt(10)) {
                0 -> Event.SleepRequested
                1 -> Event.Resume
                2 -> Event.MemoryTrim
                3,4 -> Event.WheelPrevious
                5,6 -> Event.WheelNext
                else -> Event.Tap
            })
            assertTrue(r.index in 0..100 && kotlin.math.abs(r.index-old.index) <= 1)
            if (!old.visible || (old.last != null && old.now-old.last < 100)) assertEquals(old.index,r.index)
        }
        assertTrue(r.accepted > 100 && r.coalesced > 100)
        println("1000 seeded events, ${r.accepted} moves, ${r.coalesced} ignored navigation events")
    }

    @Test fun terminalAndClock() {
        var r = Reader().reduce(Event.Wake).reduce(Event.ImportCommitted(100))
        repeat(100) {
            r = r.reduce(Event.DecodeSucceeded(it)).reduce(Event.ClockAdvance(100)).reduce(Event.Tap)
            assertEquals(it+1,r.index)
            assertEquals(r.index,r.reduce(Event.DecodeSucceeded(it+1)).reduce(Event.Tap).index)
        }
        assertEquals(Mode.END,r.reduce(Event.ClockAdvance(999)).reduce(Event.Tap).mode)
        assertEquals(99,r.reduce(Event.ClockAdvance(100)).reduce(Event.WheelPrevious).index)
        repeat(100) { r = r.reduce(Event.SleepRequested).reduce(Event.Wake) }
        assertEquals(Mode.END,r.mode)
        assertThrows(IllegalArgumentException::class.java) { r.reduce(Event.ImportCommitted(101)) }
    }

    @Test fun ongoingReaderNeverNavigatesToTheEndCard() {
        var reader = Reader(growing = true).reduce(Event.Resume).reduce(Event.ImportCommitted(1))
        repeat(1200) { n ->
            reader = reader.reduce(Event.DecodeSucceeded(n)).reduce(Event.ClockAdvance(200))
            assertEquals(n, reader.index)
            for (event in listOf(Event.Tap, Event.WheelNext)) {
                assertEquals(Mode.PAGE, reader.reduce(event).mode)
                assertEquals(n, reader.reduce(event).index)
            }
            reader = reader.copy(count = n + 2).reduce(Event.Tap)
        }
        assertEquals(1200, reader.index)
    }

    @Test fun gesturesAndFailure() {
        val p = Pointer()
        p.down(1); p.down(2); assertFalse(p.up(1))
        p.down(1); p.reject(); assertFalse(p.up(1))
        p.down(1); p.cancel(); assertFalse(p.up(1))
        p.down(1); assertTrue(p.up(1)); assertFalse(p.up(1))
        val r = Reader().reduce(Event.Resume).reduce(Event.ImportCommitted(2))
        assertEquals(r,r.reduce(Event.DecodeFailed(1)))
        assertEquals(Mode.FALLBACK,r.reduce(Event.DecodeFailed(0)).mode)
    }
}
