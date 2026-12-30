package org.primer.book

import org.junit.Assert.*
import org.junit.Test

class ReplayTest {
    private val state = ReaderState(true, false, false, false, false, true, true, false, false, Pending.NONE)
    @Test fun boundedNoIdentifiersOrWallClock() {
        var t = 555000000L
        val log = ReaderDiagnostics { t++ }
        repeat(500) { log.signal(ReaderSignal.FOCUS) }
        log.decision(ReaderInput.TAP, state, ReaderAction.ADVANCE)
        val rows = log.snapshot()
        assertEquals(128, rows.size)
        assertEquals("v1:0:FOCUS", rows.first())
        assertEquals("v1:127:TAP:1000011000:ADVANCE", rows.last())
        assertEquals(1, ReaderReplay.verify(rows.mapIndexed { i, r -> "Row: $i event=$r" }))
    }

    @Test fun longDragCannotEvictTheInteractionThatPrecededIt() {
        var t = 0L
        val log = ReaderDiagnostics { t }
        log.signal(ReaderSignal.FOCUS)
        repeat(450) { t = it.toLong(); log.signal(ReaderSignal.INTERRUPT) }
        t = 500
        log.signal(ReaderSignal.INTERRUPT)
        log.decision(ReaderInput.TAP, state, ReaderAction.ADVANCE)
        log.signal(ReaderSignal.INTERRUPT)
        assertEquals(listOf("v1:0:FOCUS", "v1:0:INTERRUPT", "v1:500:INTERRUPT",
            "v1:500:TAP:1000011000:ADVANCE", "v1:500:INTERRUPT"), log.snapshot())
        assertEquals(1, ReaderReplay.verify(log.snapshot()))
    }

    @Test fun replayCoversEveryInputAndFlagCombination() {
        val log = ReaderDiagnostics { 0L }
        for (i in 0..511) {
            fun bit(n: Int) = i and (1 shl n) != 0
            for (pending in Pending.entries) {
                val sample = ReaderState(bit(0), bit(1), bit(2), bit(3), bit(4), bit(5), bit(6), bit(7), bit(8), pending)
                ReaderInput.entries.forEach { log.decision(it, sample, ReaderInteractionController.decide(it, sample)) }
            }
            if (i % 4 == 3) assertEquals(log.snapshot().size, ReaderReplay.verify(log.snapshot()))
        }
    }

    @Test fun rejectInvalidAndDivergentReplay() {
        val first = "v1:0:VISIBLE"
        for (bad in listOf("v2:0:FOCUS", "v1:-1:VISIBLE", "v1:1:text", "v1:1:TAP:1000011009:ADVANCE",
            "v1:1:TAP:1000011000:ADVANCE:extra", "a".repeat(129))) {
            assertThrows(IllegalArgumentException::class.java) { ReaderReplay.verify(listOf(first, bad)) }
        }
        assertThrows(IllegalArgumentException::class.java) { ReaderReplay.verify(List(129) { first }) }
        assertThrows(IllegalArgumentException::class.java) { ReaderReplay.verify(listOf(first, "v1:4:FOCUS", first)) }
        assertThrows(IllegalStateException::class.java) {
            ReaderReplay.verify(listOf("v1:0:TAP:1000011000:IGNORE"))
        }
    }
}
