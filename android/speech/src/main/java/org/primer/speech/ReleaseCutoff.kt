package org.primer.speech

/** Use a conservative frame end bound. All timestamps are in Android uptime milliseconds. */
internal class ReleaseCutoff(private val deliveryMs: Long = SpeechHold.DELIVERY_MS) {
    @Volatile private var end = Long.MAX_VALUE
    val released get() = end != Long.MAX_VALUE

    fun end(at: Long, now: Long): Boolean {
        if (at < 0 || at > now || now - at > deliveryMs || released) return false
        end = at
        return true
    }

    fun waitForRelease(frame: Long, now: Long) = !released && now - frame <= deliveryMs
    fun includes(frame: Long) = frame < end
}
