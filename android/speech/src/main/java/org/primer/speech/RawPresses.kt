package org.primer.speech

/** Main-thread classifier for raw side-button events, in uptime milliseconds. */
class RawPresses {
    data class Event(val phase: String, val first: Long, val down: Long, val at: Long)

    private var focus = -1L
    private var first = -1L
    private var lastUp = -1L
    private var lastDown = -1L
    private var quietUntil = 0L
    private var clicks = 0
    private var origin = -1L
    private var lastEdge = -1L
    private var listening = false
    private var lease = -1L

    fun reset() {
        focus = -1L
        lastUp = -1L
        lastDown = -1L
        quietUntil = 0L
        clearSequence()
    }

    private fun clearSequence() {
        clicks = 0
        first = -1L
        origin = -1L
        listening = false
        lease = -1L
    }

    private fun cancel(now: Long): List<Event> {
        // The receiver also owns a delayed single and a possible triple. A missed
        // DOWN leaves origin unset, but a later edge still invalidates those clicks.
        val event = if (clicks > 0) listOf(Event("cancel", first, origin, now))
            else emptyList()
        clearSequence()
        return event
    }

    fun edge(phase: String?, down: Long, at: Long, now: Long, session: Long): List<Event> {
        if (session != focus || (phase == "down" && origin >= 0 && down >= lease)) {
            val canceled = cancel(now)
            if (session != focus) reset()
            focus = session
            // Keep the first new physical press after focus loss or a missed UP.
            if (canceled.isNotEmpty()) return canceled + edge(phase, down, at, now, session)
        }
        if (session < 0 || down <= session || at < down || now < at ||
            now - at > DoubleHold.DELIVERY_MS) return cancel(now)
        if (phase == "down") {
            if (origin >= 0 || down <= lastUp || down <= lastDown || down != at ||
                down < quietUntil) return cancel(now)
            lastDown = down
            if (down - lastUp > DoubleHold.DELIVERY_MS) clearSequence()
            origin = down
            lastEdge = at
            lease = down + DoubleHold.LEASE_MS
            return if (clicks == 1) listOf(Event("down", first, down, at)) else emptyList()
        }
        if (origin != down || at < lastEdge || now >= lease) return cancel(now)
        if (phase == "held") {
            if (at == lastEdge || at - down < DoubleHold.START_MS) return cancel(now)
            lastEdge = at
            lease = at + DoubleHold.LEASE_MS
            if (clicks != 1) return emptyList()
            if (listening) return listOf(Event("held", first, down, at))
            // A delayed short UP is not a hold. Only a positive scan sample
            // taken near the threshold may open the microphone.
            if (at - down > DoubleHold.START_MS + DoubleHold.DELIVERY_MS) return cancel(now)
            listening = true
            return listOf(Event("start", first, down, at))
        }
        if (phase != "up") return cancel(now)
        if (at - down <= DoubleHold.DELIVERY_MS) {
            if (clicks == 0) first = at
            val click = Event("click", first, down, at)
            lastUp = at
            origin = -1L
            listening = false
            if (++clicks == 3) {
                quietUntil = at + 1000L
                clearSequence()
            }
            return listOf(click)
        }
        if (!listening || at - down < DoubleHold.START_MS) return cancel(now)
        val finish = Event("finish", first, down, at)
        clearSequence()
        return listOf(finish)
    }
}
