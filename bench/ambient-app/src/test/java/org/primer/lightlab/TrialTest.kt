package org.primer.lightlab

import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer

class TrialTest {
    private val gauge = Gauge(-300000, 800000, 4000, 290, 0, 80, 0)

    @Test fun changeLightBeforeHoldingForTenSeconds() {
        assertEquals("Leave USB connected", prompt(PROBE, 8).instruction)
        assertEquals("Unplug USB", prompt(-1, 175).title)
        assertEquals(20, prompt(0, 20).seconds)
        for (i in 1..9) {
            assertEquals(10, prompt(i, 20).seconds)
            assertTrue(prompt(i, 11).title.endsWith("SET UP"))
            assertEquals(1, prompt(i, 11).seconds)
            assertTrue(prompt(i, 10).title.endsWith("HOLD"))
            assertEquals(10, prompt(i, 10).seconds)
            assertEquals(1, prompt(i, 1).seconds)
        }
        for (dark in listOf(2, 8)) {
            assertEquals("Shade with your hand", prompt(dark, 20).instruction)
            assertEquals("Keep your hand in place", prompt(dark, 1).instruction)
        }
    }

    @Test fun pluggedProbeRequiresThreeFreshSamplesBeforeUnplug() {
        val run = Trial(0, checkFirst = true)
        val usb = gauge.copy(plug = 2, ua = 120_000)
        run.tick(0, usb, 123.0)
        assertEquals(PROBE, run.block)
        assertTrue(run.camera)
        run.tick(500, usb, 12.0)
        run.tick(700, usb, null)
        run.tick(1000, usb, 12.0)
        assertTrue(run.camera)
        run.tick(1200, usb, 0.0)
        assertEquals(-1, run.block)
        assertFalse(run.camera)
        run.tick(1500, usb, null)
        for (t in 0L..200000L step 200L) run.tick(2000 + t, gauge, 5.0)
        assertFalse(run.result().contains(",12.0,"))
        assertEquals(1001, run.result().trimEnd().lines().size)
    }

    @Test fun coldStartRejectsEarlyUnplugAndMissingInput() {
        val run = Trial(0, checkFirst = true)
        val usb = gauge.copy(plug = 2)
        run.tick(0, usb, null)
        assertThrows(TrialFailure::class.java) { run.tick(500, gauge, null) }
        assertThrows(TrialFailure::class.java) { run.tick(PROBE_MS, usb, null) }
        val pairs = ScalarPairs(0)
        assertNull(pairs.take(5000, checkingUsb = true))
        assertThrows(TrialFailure::class.java) { pairs.take(PROBE_MS, checkingUsb = true) }
    }

    @Test fun explicitUnplugStartsTenBlocksWithNoStaleReadings() {
        val trial = Trial(0)
        trial.tick(1000, gauge.copy(plug = 2, ua = 500000), null)
        assertNull(trial.phase)
        assertThrows(IllegalStateException::class.java) { trial.result() }
        for (t in 0L..200000L step 200L) trial.tick(2000 + t, gauge, 7.5)
        val lines = trial.result().trimEnd().lines()
        assertEquals(1001, lines.size)
        assertEquals("ms,block,mode,signal,ua,uah,mv,temp,plug,level,thermal", lines.first())
        val names = "warm static dark room bright static bright room dark static".split(" ")
        for ((i, line) in lines.drop(1).withIndex()) {
            val fields = line.split(',')
            assertEquals(11, fields.size)
            assertEquals((i * 200).toString(), fields[0])
            assertEquals((i / 100).toString(), fields[1])
            assertEquals(names[i / 100], fields[2])
            val blank = i % 100 == 0 || fields[2] in listOf("warm", "static")
            assertEquals(if (blank) "" else "7.5", fields[3])
        }
        assertThrows(IllegalStateException::class.java) { trial.tick(203000, gauge, null) }
    }

    @Test fun unsafeOrUnreliableGaugeAborts() {
        for (bad in listOf(gauge.copy(thermal = 2), gauge.copy(temp = 406), gauge.copy(mv = 0),
            gauge.copy(plug = 1), gauge.copy(level = 29), gauge.copy(ua = Int.MIN_VALUE))) {
            val trial = Trial(0)
            trial.tick(0, gauge, null)
            assertThrows(IllegalStateException::class.java) { trial.tick(200, bad, null) }
        }
        val trial = Trial(0)
        assertThrows(IllegalStateException::class.java) { trial.tick(180001, gauge, null) }
        trial.tick(100, gauge, null)
        assertThrows(IllegalStateException::class.java) { trial.tick(1101, gauge, null) }
    }

    @Test fun normalizeBlackLevelAndMatchExposure() {
        assertEquals(0.0, relativeLight(16, 200, 5000000), 0.0)
        assertEquals(50.0, relativeLight(66, 100, 10000000), 0.0)
        assertEquals(50.0, relativeLight(116, 200, 10000000), 0.0)
        assertThrows(IllegalArgumentException::class.java) { relativeLight(15, 100, 1) }
        assertThrows(IllegalArgumentException::class.java) { relativeLight(236, 100, 1) }
        assertThrows(IllegalArgumentException::class.java) { relativeLight(120, 0, 1) }
        assertThrows(IllegalArgumentException::class.java) { relativeLight(120, 10, 0) }
    }

    @Test fun skipMissingWarmupMetadataWithoutReusingAnotherFramesExposure() {
        val pairs = ScalarPairs(100)
        pairs.frame(120, 123L, 235)
        pairs.metadata(130, 123L, 100, null)
        pairs.frame(150, 124L, 199)
        pairs.metadata(155, 124L, null, 10000000L)
        pairs.metadata(160, null, 100, 20000000L)
        assertNull(pairs.take(200))
        pairs.metadata(210, 125L, 100, 10000000L)
        pairs.frame(230, 125L, 66)
        assertEquals(50.0, pairs.take(250)!!, 0.0)
        assertNull(pairs.take(300))
        pairs.frame(340, 126L, 116)
        pairs.metadata(350, 126L, 200, 10000000L)
        assertEquals(50.0, pairs.take(400)!!, 0.0)
    }

    @Test fun stalledMeterReportsTheSpecificMissingInput() {
        fun reason(setup: ScalarPairs.() -> Unit): String {
            val pairs = ScalarPairs(0).apply(setup)
            assertNull(pairs.take(2999))
            return assertThrows(TrialFailure::class.java) { pairs.take(3000) }.reason
        }
        assertEquals("No scalar frames", reason {})
        assertEquals("No sensor timestamp", reason { frame(200, 105, 50) })
        assertEquals("No valid ISO", reason {
            frame(200, 105, 50)
            metadata(201, 105, 0, 10000000L)
        })
        assertEquals("No exposure time", reason {
            frame(200, 105, 50)
            metadata(201, 105, 100, null)
        })
        assertEquals("Timestamps unmatched", reason {
            frame(200, 105, 50)
            metadata(201, 106, 100, 10000000L)
        })
    }

    @Test fun uniformChecksEverySampleButSkipsPadding() {
        val plane = ByteBuffer.allocate(17)
        plane.position(1)
        for (i in listOf(1, 3, 5, 9, 11, 13)) plane.put(i, 128.toByte())
        uniform(plane, 3, 2, 8, 2, 128)
        uniform(plane, 2, 2, 8, 4, 128)
        assertEquals(1, plane.position())
        plane.put(13, 127)
        assertThrows(IllegalStateException::class.java) { uniform(plane, 3, 2, 8, 2, 128) }
        assertThrows(IllegalArgumentException::class.java) { uniform(plane, 3, 2, 4, 2, 128) }
    }

    @Test fun markerRequiresExactVersionAndMatchingReadableYaml() {
        val marker = File.createTempFile("marker", ".yaml")
        try {
            marker.writeText("abc")
            val digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
            fun valid(current: String = "1797958529", expected: String = "1797958529",
                      version: String? = "PrimerLightLab/1") =
                markerMatches(current, expected, version, digest, marker)
            assertTrue(valid())
            assertFalse(valid(current = "0"))
            assertFalse(valid(expected = ""))
            assertFalse(valid(version = null))
            assertFalse(valid(version = "PrimerLightLab/2"))
            marker.writeText("xyz")
            assertFalse(valid())
            assertTrue(marker.delete())
            assertTrue(valid())
            assertFalse(valid(version = null))
        } finally { marker.delete() }
    }
}
