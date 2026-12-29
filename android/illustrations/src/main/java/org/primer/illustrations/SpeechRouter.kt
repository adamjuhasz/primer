package org.primer.illustrations

import com.google.gson.JsonObject
import java.math.BigInteger

internal const val MAX_SPEECH = 3_000_000

internal fun speechMicros(input: String): BigInteger =
    BigInteger.valueOf(input.codePointCount(0, input.length) * 40L)

internal class SpeechRouter(
    private val transport: (String, ByteArray?, String?) -> ByteArray = ::request
) {
    fun speak(key: String, voice: String, input: String, log: InferenceLog? = null): ByteArray {
        require(voice in setOf("sarah", "george", "lily"))
        require(input.length in 1..2048 && input.isNotBlank())
        require(key.isNotBlank() && !input.contains(key) &&
            !input.contains("sk-or-", true) && !input.contains("Bearer ", true))
        require(Charsets.UTF_8.newEncoder().canEncode(input))
        val payload = JsonObject().apply {
            addProperty("model", "elevenlabs/eleven-v4-turbo")
            addProperty("voice", voice)
            addProperty("input", input)
            addProperty("response_format", "mp3")
            add("provider", JsonObject().apply { addProperty("data_collection", "deny") })
        }
        val body = payload.toString().toByteArray()
        log?.start(payload)
        val start = System.nanoTime()
        val bytes = try { transport("/audio/speech", body, key) }
            finally { log?.elapsed(System.nanoTime() - start) }
        log?.checking("audio")
        require(bytes.size in 4..MAX_SPEECH)
        log?.speech(bytes)
        validateMp3(bytes)
        return bytes
    }
}

private val mpeg1Rates = intArrayOf(0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
private val lowerRates = intArrayOf(0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
private val frequencies = intArrayOf(44100, 48000, 32000)

// Check every Layer III frame boundary, including the last frame on a truncated stream.
private fun validateMp3(bytes: ByteArray) {
    fun octet(index: Int) = bytes[index].toInt() and 255
    var offset = 0
    if (octet(0) == 73 && octet(1) == 68 && octet(2) == 51) {
        require(bytes.size >= 10 && octet(3) in 2..4)
        for (index in 6..9) {
            require(octet(index) < 128)
            offset = offset * 128 + octet(index)
        }
        offset += if (octet(4) == 0 && octet(3) == 4 && octet(5) and 16 != 0) 20 else 10
    }
    var frames = 0
    var frequency = 0
    while (offset < bytes.size) {
        if (bytes.size - offset == 128 && bytes.decodeToString(offset, offset + 3) == "TAG") break
        require(bytes.size - offset >= 4)
        val header = octet(offset + 1)
        require(octet(offset) == 255 && header and 0xe6 == 0xe2)
        val version = header shr 3 and 3
        val rate = octet(offset + 2)
        val bitrate = rate shr 4
        val sample = rate shr 2 and 3
        require(version != 1 && bitrate in 1..14 && sample < 3)
        val hz = frequencies[sample] shr when (version) {
            3 -> 0 // MPEG-1
            2 -> 1 // MPEG-2
            else -> 2 // MPEG-2.5
        }
        require(frequency == 0 || frequency == hz)
        frequency = hz
        val length = if (version == 3) 144000 * mpeg1Rates[bitrate] / hz
            else 72000 * lowerRates[bitrate] / hz
        offset += length + (rate shr 1 and 1)
        require(offset <= bytes.size)
        frames++
    }
    require(frames >= 2)
}
