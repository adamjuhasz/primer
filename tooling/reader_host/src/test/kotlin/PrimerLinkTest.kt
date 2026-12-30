package org.primer.book

import android.content.Intent
import android.os.Process
import com.google.gson.JsonParser
import java.io.File
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import primer.ButtonEvent
import primer.ButtonGestureDetector

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = Config.NONE)
class PrimerLinkTest {
    private val spec = JsonParser.parseString(File(checkNotNull(System.getProperty("reader.contract"))).readText()).asJsonObject
    private val direct = JsonParser.parseString(File(checkNotNull(System.getProperty("reader.directContract"))).readText()).asJsonObject
    private val api = spec["minApi"].asInt
    private val uid = spec["senderUid"].asInt

    @Test fun installedRelayAndReaderAgree() {
        assertEquals(2, spec["version"].asInt)
        assertEquals(direct["version"].asInt, PrimerLink.VERSION)
        assertEquals(6, direct["stage"].asInt)
        assertEquals(PrimerLink.V3, direct["action"].asString)
        assertEquals(PrimerLink.Protocol.DIRECT.speechTaps, direct["layouts"].asJsonObject["hold_to_talk"].asJsonObject["speech"].asInt)
        assertEquals(1, direct["layouts"].asJsonObject["hold_to_talk"].asJsonObject["shutdown"].asInt)
        assertEquals("hold_to_talk", direct["defaultLayout"].asString)
        assertEquals("String", direct["extras"].asJsonObject["layout"].asString)
        assertEquals(spec["extras"], direct["extras"].asJsonObject.deepCopy().apply { remove("layout") })
        for (key in spec.keySet() - setOf("action", "version", "stage", "extras")) {
            assertEquals(key, spec[key], direct[key])
        }
        assertEquals(5, spec["stage"].asInt)
        assertEquals(api, PrimerLink.MIN_API)
        assertEquals(Process.SYSTEM_UID, uid)
        assertEquals(spec["package"].asString, PrimerLink.BOOK)
        assertEquals(spec["action"].asString, PrimerLink.V2)
        assertEquals(spec["permission"].asString, PrimerLink.PERMISSION)
        assertEquals(spec["launcher"].asString, PrimerLink.LAUNCHER)
        assertEquals(spec["legacy"].asJsonArray.map { it.asString }, listOf(PrimerLink.CLICK, PrimerLink.VOICE))
        val timing = spec["timingMs"].asJsonObject
        assertEquals(timing["firstSample"].asLong, ButtonGestureDetector.FIRST_SAMPLE_MS)
        assertEquals(timing["delivery"].asLong, ButtonGestureDetector.DELIVERY_MS)
        assertEquals(timing["lease"].asLong, ButtonGestureDetector.LEASE_MS)
        assertEquals(ButtonEvent.Action.entries.map { it.name.lowercase() }, spec["phases"].asJsonArray.map { it.asString })
    }

    @Test fun filterAndSenderIdentityAreIndependentGates() {
        for (sdk in listOf(api - 1, api, api + 2)) for (voice in listOf(true, false)) {
            val filter = PrimerLink.filter(sdk, voice)
            assertEquals(sdk >= api, filter.hasAction(PrimerLink.V2))
            assertEquals(sdk >= api, filter.hasAction(PrimerLink.V3))
            assertEquals(voice, filter.hasAction(PrimerLink.VOICE))
            assertTrue(filter.hasAction(PrimerLink.CLICK))
            for (sender in listOf(uid, 2000, -1, 10001)) {
                val trusted = sdk >= api && sender == uid
                assertEquals(trusted, PrimerLink.accepts(PrimerLink.V2, sdk, sender, voice))
                assertEquals(trusted && voice, PrimerLink.accepts(PrimerLink.VOICE, sdk, sender, voice))
                assertEquals(!voice || trusted, PrimerLink.accepts(PrimerLink.CLICK, sdk, sender, voice))
                assertEquals(trusted, PrimerLink.accepts(PrimerLink.V3, sdk, sender, voice))
                assertFalse(PrimerLink.accepts("org.primer.book.SIDE_KEY_V4", sdk, sender, voice))
            }
        }
        val actions = listOf(PrimerLink.V2, PrimerLink.V3, PrimerLink.CLICK)
        for (first in actions) for (second in actions) {
            val sequence = PrimerLink.Sequence()
            assertTrue(sequence.accept(fresh(first)))
            assertEquals(first == second, sequence.accept(fresh(second)))
            assertTrue(sequence.accept(fresh(first)))
            sequence.clear()
            assertTrue(sequence.accept(fresh(second)))
        }
    }

    private class Clock : ButtonGestureDetector.Scheduler {
        var now = 0L
        var deadline = -1L
        override fun uptimeMillis() = now
        override fun postAtTime(task: Runnable, uptimeMillis: Long) { deadline = uptimeMillis }
        override fun removeCallbacks(task: Runnable) { deadline = -1 }
    }

    private val clock = Clock()
    private val callbacks = mutableListOf<String>()
    private val sequence = PrimerLink.Sequence()
    private val gestures = ReaderButtonGestures(clock,
        preparePage = { { callbacks.add("page") } },
        newStory = { callbacks.add("reset") },
        voice = { phase, _, _ -> callbacks.add(phase) },
        cancelSpeech = { callbacks.add("cancel") }, protocol = { checkNotNull(sequence.protocol) })

    private fun wire(row: String): Intent {
        val data = row.split(':')
        return Intent(spec["action"].asString).setPackage(spec["package"].asString)
            .putExtra("phase", data[0]).putExtra("down", data[1].toLong())
            .putExtra("at", data[2].toLong()).putExtra("previousDown", data[3].toLong())
            .putExtra("continueUntil", data[4].toLong())
    }

    private fun fresh(action: String, layout: String = "hold_to_talk") =
        wire("down:100:100:-1:-1").setAction(action).putExtra("layout", layout)

    @Test fun layoutIsMandatoryAndChangesOnlyOnNewPhysicalSequences() {
        val malformed = fresh(PrimerLink.V3).apply { removeExtra("layout") }
        assertFalse(sequence.accept(malformed))
        assertFalse(sequence.accept(fresh(PrimerLink.V3, "unknown")))
        assertTrue(sequence.accept(fresh(PrimerLink.V3)))
        assertEquals(PrimerLink.Protocol.DIRECT, sequence.protocol)
        val next = fresh(PrimerLink.V3, "click_hold_to_talk")
        assertFalse(sequence.accept(Intent(next).putExtra("phase", "held")))
        assertFalse(sequence.accept(Intent(next).putExtra("previousDown", 95L)))
        assertTrue(sequence.accept(Intent(next).putExtra("phase", "cancel")))
        assertEquals(PrimerLink.Protocol.DIRECT, sequence.protocol)
        assertTrue(sequence.accept(next.putExtra("down", 1200L).putExtra("at", 1200L)))
        assertEquals(PrimerLink.Protocol.LINKED, sequence.protocol)
        assertFalse(sequence.accept(fresh(PrimerLink.V2)))
    }

    @Test fun previousLayoutIsAvailableOverTheNewWireWithoutRestart() {
        assertTrue(sequence.accept(fresh(PrimerLink.V3)))
        File(checkNotNull(System.getProperty("reader.buttons"))).forEachLine { row ->
            val intent = wire(row).setAction(PrimerLink.V3).putExtra("layout", "click_hold_to_talk")
            assertTrue(row, sequence.accept(intent))
            val event = PrimerLink.event(intent, 1)
            clock.now = event.eventTime
            assertTrue(row, gestures.detector.onButtonEvent(event))
        }
        assertEquals(listOf("down", "start", "finish", "page"), callbacks.filter { it != "held" })
    }

    @Test fun rawSystemTraceGoesThroughAndroidIntentsToActualReaderCallbacks() {
        File(checkNotNull(System.getProperty("reader.buttons"))).forEachLine { row ->
            val intent = wire(row)
            assertTrue(sequence.accept(intent))
            val event = PrimerLink.event(intent, 1)
            clock.now = event.eventTime
            assertTrue(row, clock.deadline == -1L || clock.now < clock.deadline)
            assertTrue(row, gestures.detector.onButtonEvent(event))
        }
        assertEquals(listOf("down", "start", "finish", "page"), callbacks.filter { it != "held" })
        assertTrue(callbacks.count { it == "held" } >= 10)
        assertEquals(-1L, clock.deadline)
    }

    @Test fun directFirmwareTraceTalksOnFirstHoldAndAdvancesOnNextClick() {
        File(checkNotNull(System.getProperty("reader.directButtons"))).forEachLine { row ->
            val intent = wire(row).setAction(direct["action"].asString).putExtra("layout", "hold_to_talk")
            assertTrue(sequence.accept(intent))
            val event = PrimerLink.event(intent, 1)
            clock.now = event.eventTime
            assertTrue(row, gestures.detector.onButtonEvent(event))
        }
        assertEquals(listOf("down", "start", "finish", "down", "click", "page"), callbacks.filter { it != "held" })
        assertEquals(11, callbacks.count { it == "held" })
        assertEquals(-1L, clock.deadline)
    }

    @Test fun claimedSystemDoubleConsumesThirdPressButLeavesNextReaderTripleAndSingleAlone() {
        File(checkNotNull(System.getProperty("reader.claimedButtons"))).forEachLine { row ->
            val intent = wire(row).setAction(PrimerLink.V3).putExtra("layout", "hold_to_talk")
            assertTrue(row, sequence.accept(intent))
            val event = PrimerLink.event(intent, 1)
            clock.now = event.eventTime
            gestures.detector.onButtonEvent(event)
            val actions = callbacks.filter { it != "down" && it != "click" }
            assertEquals(row, buildList {
                if (clock.now >= 420) add("cancel")
                if (clock.now >= 1470) add("cancel")
                if (clock.now >= 2500) add("reset")
                if (clock.now >= 5500) add("page")
            }, actions)
        }
        assertEquals(5500L, clock.now)
        assertEquals(-1L, clock.deadline)
    }

    @Test fun wrongTargetMissingExtraWrongTypeAndStaleInputNeverArm() {
        val row = "down:100:100:-1:-1"
        for (bad in listOf(wire(row).setPackage("other"), wire(row).setAction(PrimerLink.CLICK))) {
            assertThrows(IllegalArgumentException::class.java) { PrimerLink.event(bad, 1) }
        }
        clock.now = 100
        for (name in spec["extras"].asJsonObject.keySet()) {
            val missing = wire(row).apply { removeExtra(name) }
            assertFalse(name, gestures.detector.onButtonEvent(PrimerLink.event(missing, 1)))
        }
        assertFalse(gestures.detector.onButtonEvent(PrimerLink.event(wire(row).putExtra("down", 100), 1)))
        clock.now = 451
        assertFalse(gestures.detector.onButtonEvent(PrimerLink.event(wire(row), 1)))
        assertTrue(callbacks.isEmpty())
    }
}
