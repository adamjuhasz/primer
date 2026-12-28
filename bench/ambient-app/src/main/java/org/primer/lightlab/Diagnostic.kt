package org.primer.lightlab

import java.io.File
import java.nio.ByteBuffer
import java.security.MessageDigest

internal fun markerMatches(current: String, expected: String, version: String?, digest: String, marker: File): Boolean {
    if (current != "1797958529" || expected != current || !digest.matches(Regex("[a-f0-9]{64}"))) return false
    if (version != "PrimerLightLab/1") return false
    // SELinux may hide the vendor tree. The mandatory Camera2 marker is still checked above.
    if (!marker.canRead()) return true
    if (!marker.isFile || marker.length() !in 1..65536L) return false
    val hash = MessageDigest.getInstance("SHA-256")
    marker.inputStream().use { stream ->
        val buffer = ByteArray(4096)
        var total = 0
        while (true) {
            val n = stream.read(buffer)
            if (n < 0) break
            total += n
            if (total > 65536) return false
            hash.update(buffer, 0, n)
        }
        if (total == 0) return false
    }
    return hash.digest().joinToString("") { "%02x".format(it) } == digest
}

/** Check the diagnostic sentinel in-place. Ignore padding and never copy, encode or log pixels. */
internal fun uniform(plane: ByteBuffer, width: Int, height: Int, rowStride: Int,
                     pixelStride: Int, expected: Int) {
    require(width in 1..320 && height in 1..240 && pixelStride in 1..4)
    require(rowStride in (width - 1) * pixelStride + 1..8192)
    val start = plane.position()
    val code = expected.toByte()
    for (row in 0 until height) {
        var offset = start + row * rowStride
        repeat(width) {
            check(plane.get(offset) == code)
            offset += pixelStride
        }
    }
}

/** Never substitute a previous frame's exposure. The first few results can lack sensor controls. */
internal class ScalarPairs(start: Long) {
    private data class Pairing(var y: Int? = null, var iso: Int? = null, var exposure: Long? = null)
    private val pending = linkedMapOf<Long, Pairing>()
    private var latest: Double? = null
    private var last = start
    private var lastFrame = -1L
    private var lastResult = -1L
    private var lastExposure = -1L
    private var lastIso = -1L

    fun frame(now: Long, timestamp: Long, y: Int) {
        require(y in 16..235)
        if (timestamp <= 0) return
        lastFrame = now
        pair(now, timestamp) { this.y = y }
    }

    fun metadata(now: Long, timestamp: Long?, iso: Int?, exposure: Long?) {
        if (timestamp == null || timestamp <= 0) return
        lastResult = now
        if (iso != null && iso in 32..2400) lastIso = now
        if (exposure != null && exposure > 0) lastExposure = now
        if (iso == null || iso !in 32..2400 || exposure == null || exposure <= 0) return
        pair(now, timestamp) {
            this.iso = iso
            this.exposure = exposure
        }
    }

    private inline fun pair(now: Long, timestamp: Long, update: Pairing.() -> Unit) {
        val values = pending.getOrPut(timestamp) { Pairing() }.apply(update)
        if (pending.size > 12) pending.remove(pending.keys.first())
        val result = relativeLight(values.y ?: return, values.iso ?: return, values.exposure ?: return)
        pending.remove(timestamp)
        latest = result
        last = now
    }

    fun take(now: Long, checkingUsb: Boolean = false): Double? {
        if (now - last >= (if (checkingUsb) PROBE_MS else 3000L)) throw TrialFailure(when {
            lastFrame <= last -> "No scalar frames"
            lastResult <= last -> "No sensor timestamp"
            lastExposure <= last -> "No exposure time"
            lastIso <= last -> "No valid ISO"
            else -> "Timestamps unmatched"
        })
        return latest.also { latest = null }
    }
}
