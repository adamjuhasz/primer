package org.primer.lightlab

import org.junit.Assert.*
import org.junit.Test

class BurstTraceTest {
    private val gauge = Gauge(-170_000, 800_000, 4000, 290, 0, 80, 0)
    @Test fun scheduleAndShams() {
        assertEquals(1_530_000L, BurstPlan.DURATION)
        assertEquals("warm", BurstPlan.mode(29_999))
        assertEquals("idle", BurstPlan.mode(30_000))
        for (cycle in 1..5) {
            val t = 180_000L + (cycle - 1) * 300_000L
            assertEquals(t, BurstPlan.at(cycle))
            for (i in -2..2) {
                val ms = t + i * 60_000L
                assertEquals(cycle, BurstPlan.block(ms))
                assertEquals("idle", BurstPlan.mode(ms - 1))
                assertEquals(if (i == 0) "burst" else "sham", BurstPlan.mode(ms))
                assertEquals(BurstPlan.mode(ms), BurstPlan.mode(ms + 1999))
                assertEquals("idle", BurstPlan.mode(ms + 2000))
            }
        }
        assertEquals(5, BurstPlan.block(BurstPlan.DURATION))
    }

    @Test fun fullTrialWithBlockedShutdownAndNoReusedReadings() {
        val t = BurstTrace()
        for (ms in 0L..BurstPlan.DURATION step 100L) {
            val b = BurstPlan.block(ms)
            if (b > 0) when (ms - BurstPlan.at(b)) {
                0L -> t.event(ms, b, "request")
                200L -> t.event(ms, b, "opened")
                500L, 600L, 1900L -> t.light(0.15)
                2000L -> t.event(ms, b, "close")
                2800L -> t.event(ms, b, "closed")
            }
            t.sample(ms, gauge)
        }
        val result = t.finish()
        assertTrue(t.hasClosed(5))
        assertEquals(25, result.events.trim().lines().size - 1)
        assertEquals(15301, result.readings.trim().lines().size - 1)
        assertEquals(15, result.readings.lineSequence().count { it.contains(",0.15,") })
        assertTrue(result.events.contains("180500,1,first\n"))
        assertTrue(result.readings.contains("182400,1,idle,,"))
        assertThrows(IllegalStateException::class.java) { t.sample(BurstPlan.DURATION + 100, gauge) }
        System.getProperty("burst.fixture")?.let { dir ->
            java.io.File(dir, "test-burst.csv").writeText(result.readings)
            java.io.File(dir, "test-events.csv").writeText(result.events)
        }
    }

    @Test fun refusesMissingReadingsAndEarlyShutdown() {
        val t = BurstTrace()
        assertThrows(IllegalStateException::class.java) { t.light(1.0) }
        assertThrows(IllegalStateException::class.java) { t.event(179_500, 1, "request") }
        t.event(180_100, 1, "request")
        t.event(180_300, 1, "opened")
        assertThrows(IllegalStateException::class.java) { t.event(182_100, 1, "close") }
        assertThrows(IllegalStateException::class.java) { t.event(182_500, 1, "closed") }
        assertThrows(IllegalStateException::class.java) { t.finish() }
    }

    @Test fun unsafeBatteryAndReconnectStop() {
        for (bad in listOf(gauge.copy(plug = 2), gauge.copy(level = 25), gauge.copy(temp = 420),
            gauge.copy(thermal = 2), gauge.copy(ua = Int.MIN_VALUE))) {
            assertThrows(TrialFailure::class.java) { BurstTrace().sample(0, bad) }
        }
        val t = BurstTrace()
        t.sample(0, gauge)
        assertThrows(TrialFailure::class.java) { t.sample(1001, gauge) }
    }
}
