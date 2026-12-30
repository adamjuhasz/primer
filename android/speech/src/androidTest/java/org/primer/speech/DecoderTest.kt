package org.primer.speech

import android.Manifest
import android.content.pm.PackageManager
import android.os.SystemClock
import android.os.PowerManager
import android.util.Log
import androidx.test.platform.app.InstrumentationRegistry
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import primer.StoryWords

class DecoderTest {
    @Test fun speechAfterLongSilenceStillProducesAnApprovedDirection() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        val bytes = app.assets.open("rain.pcm").use { it.readBytes() }
        val samples = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
        LocalSpeech(app).newDecoder(rolling = true).use { decoder ->
            val frame = ShortArray(800)
            repeat(480) { decoder.feed(frame) }
            while (samples.hasRemaining()) {
                samples.get(frame)
                decoder.feed(frame)
            }
            assertEquals("make it rain", decoder.finish()?.let(StoryWords::suggestion))
        }
    }

    @Test fun decodesSyntheticSpeechAndSilenceOffline() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext
        for (context in listOf(app, instrumentation.context)) {
            for (permission in listOf(Manifest.permission.RECORD_AUDIO, Manifest.permission.INTERNET)) {
                assertEquals(permission, PackageManager.PERMISSION_DENIED, context.checkSelfPermission(permission))
            }
        }
        val speech = LocalSpeech(app)
        val power = app.getSystemService(PowerManager::class.java)
        val setup = SystemClock.elapsedRealtime()
        speech.loadModel()
        assertTrue(speech.ready)
        Log.i("SpeechSmoke", "modelMs=${SystemClock.elapsedRealtime() - setup}")
        val dinosaur = "dinosaur" to "i want a dinosaur with a banana"
        for ((fixture, expected) in listOf(dinosaur, dinosaur, "bears" to "more bears",
                "rain" to "make it rain", "silence" to null)) {
            val bytes = app.assets.open("$fixture.pcm").use { it.readBytes() }
            assertTrue(bytes.isNotEmpty() && bytes.size % 1600 == 0)
            val samples = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
            val start = SystemClock.uptimeMillis()
            val duration = bytes.size / 32L
            val release = start + duration
            speech.newDecoder().use { decoder ->
                val init = SystemClock.uptimeMillis() - start
                val frame = ShortArray(800)
                var first = -1L
                while (samples.hasRemaining()) {
                    samples.get(frame)
                    // Simulated capture and key release. Hold up to one delivery window
                    // of frames back just as the live worker does.
                    val ready = minOf(release, start + samples.position() / 16 + SpeechHold.DELIVERY_MS)
                    val wait = ready - SystemClock.uptimeMillis()
                    if (wait > 0) SystemClock.sleep(wait)
                    if (!decoder.feed(frame).isNullOrBlank() && first < 0) first = SystemClock.uptimeMillis() - start
                }
                val beforeFinish = SystemClock.uptimeMillis()
                val result = decoder.finish()
                val lag = SystemClock.uptimeMillis() - release
                Log.i("SpeechSmoke", "$fixture awake=${power.isInteractive} initMs=$init durationMs=$duration " +
                    "firstMs=$first finishMs=${SystemClock.uptimeMillis()-beforeFinish} afterUpMs=$lag")
                if (expected == null) {
                    assertEquals(null, result)
                    assertEquals(-1L, first)
                } else assertEquals(expected, result?.let(StoryWords::suggestion))
                if (fixture == "dinosaur") assertTrue("Expected a live partial before release", first in 0 until duration)
                assertTrue("Result missed the warm deadline", lag < 4000)
            }
        }
    }
}
