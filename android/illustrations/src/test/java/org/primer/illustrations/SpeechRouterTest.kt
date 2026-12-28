package org.primer.illustrations

import java.math.BigInteger
import org.junit.Assert.*
import org.junit.Test

class SpeechRouterTest {
    private val frame = ByteArray(417).apply {
        this[0] = -1
        this[1] = -5
        this[2] = -112
    }
    private val audio = frame + frame

    @Test fun requestAndEstimatedCost() {
        val dir = kotlin.io.path.createTempDirectory().toFile()
        try {
            val log = InferenceLog(dir, 0, "speak")
            val router = SpeechRouter { path, body, key ->
                assertEquals("/audio/speech", path)
                assertEquals("secret", key)
                val json = requireNotNull(body).json()
                assertEquals("elevenlabs/eleven-v4-turbo", json["model"].asString)
                assertEquals("sarah", json["voice"].asString)
                assertEquals("Hi 🌙", json["input"].asString)
                assertEquals("mp3", json["response_format"].asString)
                assertEquals("deny", json["provider"].asJsonObject["data_collection"].asString)
                audio
            }
            assertArrayEquals(audio, router.speak("secret", "sarah", "Hi 🌙", log))
            assertEquals(BigInteger.valueOf(160), speechMicros("Hi 🌙"))
            log.finish(speechMicros("Hi 🌙"), null)
            val record = InferenceLog.rows(dir, 0..0).single()
            assertFalse(record.contains("secret"))
            val row = record.toByteArray().json()
            assertEquals("Hi 🌙", row["prompt"].asString)
            assertEquals("sarah", row["voice"].asString)
            assertEquals(160, row["estimatedMicrosUsd"].asInt)
            assertTrue(row["priceUsd"].isJsonNull)
            assertTrue(row["latencyUs"].asLong >= 0)
            assertEquals(audio.size, row["result"].asJsonObject["bytes"].asInt)
            assertTrue(row["result"].asJsonObject.has("sha256Base64"))
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test fun invalidInputNeverSent() {
        val router = SpeechRouter { _, _, _ -> throw AssertionError() }
        for (voice in listOf("Sarah", "other", "")) {
            assertThrows(IllegalArgumentException::class.java) { router.speak("key", voice, "Hi") }
        }
        for (input in listOf(" ", "key", "a".repeat(2049), "\uD800")) {
            assertThrows(IllegalArgumentException::class.java) { router.speak("key", "lily", input) }
        }
    }

    @Test fun malformedResponsesFailWithoutRetry() {
        for (response in listOf(ByteArray(0), "{}".toByteArray(), frame, audio.copyOf(833),
            audio + byteArrayOf(0), ByteArray(MAX_SPEECH + 1))) {
            var calls = 0
            val router = SpeechRouter { _, _, _ ->
                calls++
                response
            }
            assertThrows(IllegalArgumentException::class.java) { router.speak("key", "george", "Hi") }
            assertEquals(1, calls)
        }
    }
}
