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
    private val api = spec["minApi"].asInt
    private val uid = spec["senderUid"].asInt

    @Test fun installedRelayAndReaderAgree() {
        assertEquals(spec["version"].asInt, PrimerLink.VERSION)
        assertEquals(5, spec["stage"].asInt)
        assertEquals(api, PrimerLink.MIN_API)
        assertEquals(Process.SYSTEM_UID, uid)
        assertEquals(spec["package"].asString, PrimerLink.BOOK)
        assertEquals(spec["action"].asString, PrimerLink.LINKED)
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
            assertEquals(sdk >= api, filter.hasAction(PrimerLink.LINKED))
            assertEquals(voice, filter.hasAction(PrimerLink.VOICE))
            assertTrue(filter.hasAction(PrimerLink.CLICK))
            for (sender in listOf(uid, 2000, -1, 10001)) {
                val trusted = sdk >= api && sender == uid
                assertEquals(trusted, PrimerLink.accepts(PrimerLink.LINKED, sdk, sender, voice))
                assertEquals(trusted && voice, PrimerLink.accepts(PrimerLink.VOICE, sdk, sender, voice))
                assertEquals(!voice || trusted, PrimerLink.accepts(PrimerLink.CLICK, sdk, sender, voice))
                assertFalse(PrimerLink.accepts("org.primer.book.SIDE_KEY_V3", sdk, sender, voice))
            }
        }
        for (linked in listOf(true, false)) {
            val sequence = PrimerLink.Sequence()
            assertTrue(sequence.accept(linked))
            assertFalse(sequence.accept(!linked))
            sequence.clear()
            assertTrue(sequence.accept(!linked))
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
    private val gestures = ReaderButtonGestures(clock,
        preparePage = { { callbacks.add("page") } },
        newStory = { callbacks.add("reset") },
        voice = { phase, _, _ -> callbacks.add(phase) },
        cancelSpeech = { callbacks.add("cancel") })

    private fun wire(row: String): Intent {
        val data = row.split(':')
        return Intent(spec["action"].asString).setPackage(spec["package"].asString)
            .putExtra("phase", data[0]).putExtra("down", data[1].toLong())
            .putExtra("at", data[2].toLong()).putExtra("previousDown", data[3].toLong())
            .putExtra("continueUntil", data[4].toLong())
    }

    @Test fun rawSystemTraceGoesThroughAndroidIntentsToActualReaderCallbacks() {
        File(checkNotNull(System.getProperty("reader.buttons"))).forEachLine { row ->
            val event = PrimerLink.event(wire(row), 1)
            clock.now = event.eventTime
            assertTrue(row, clock.deadline == -1L || clock.now < clock.deadline)
            assertTrue(row, gestures.detector.onButtonEvent(event))
        }
        assertEquals(listOf("down", "start", "finish", "page"), callbacks.filter { it != "held" })
        assertTrue(callbacks.count { it == "held" } >= 10)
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
