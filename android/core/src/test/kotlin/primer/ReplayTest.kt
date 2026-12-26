package primer

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Logical events with a fake clock and decoder. No process or display timing. */
class ReplayTest {
    private fun launch(position: Int = 0): Reader {
        val boot = Reader().reduce(Event.Resume)
        assertEquals(Mode.BOOT, boot.mode)
        val pending = boot.reduce(Event.ImportCommitted(100, position))
        assertFalse(pending.ready)
        return pending.reduce(Event.DecodeSucceeded(position))
    }

    @Test fun replay() {
        repeat(30) { assertTrue(launch().ready) }
        var reader = launch()
        repeat(100) {
            val asleep = reader.reduce(Event.SleepRequested)
            assertEquals(Mode.ASLEEP, asleep.mode)
            assertEquals(reader.index, asleep.reduce(Event.Tap).index)
            reader = asleep.reduce(Event.Wake)
            assertEquals(Mode.PAGE, reader.mode)
        }
        repeat(200) { step ->
            val action = if (step % 2 == 0) Event.WheelNext else Event.WheelPrevious
            val previous = reader.index
            val pending = reader.reduce(Event.ClockAdvance(100)).reduce(action)
            assertEquals(1 - previous, pending.index)
            assertFalse(pending.ready)
            assertEquals(pending, pending.reduce(Event.DecodeSucceeded(previous)))
            reader = pending.reduce(Event.DecodeSucceeded(pending.index))
            assertTrue(reader.ready)
        }
        assertEquals(200L, reader.accepted)
        assertEquals(0L, reader.coalesced)
        val trimmed = reader.reduce(Event.MemoryTrim)
        assertEquals(1L, trimmed.trims)
        assertEquals(reader.index, trimmed.index)

        // Reconstruct from a simulated committed position after losing in-memory state.
        val committed = trimmed.reduce(Event.ClockAdvance(100)).reduce(Event.Tap).index
        reader = launch(committed)
        assertEquals(1, reader.index)
        repeat(10) {
            reader = reader.reduce(Event.Tap).reduce(Event.DecodeSucceeded(reader.index + 1))
        }
        assertEquals(1L, reader.accepted)
        assertEquals(9L, reader.coalesced)
        assertEquals(2, reader.index)
        assertEquals(Mode.FALLBACK, reader.reduce(Event.DecodeFailed(reader.index)).mode)
    }
}
