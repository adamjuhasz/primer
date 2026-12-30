package org.primer.book

/** The only permitted non-input payloads. In particular no page, voice, touch or provider data. */
internal enum class ReaderSignal {
    FOCUS, INTERRUPT, VISIBLE, TURN_REQUEST, TURN_READY, TURN_FAILED, TURN_CANCEL,
    AUDIO_REQUEST, AUDIO_START, AUDIO_COMPLETE, AUDIO_STOP, AUDIO_TIMEOUT,
    CACHE_HIT, WAIT_DRAFT, DRAFT_MISS, GENERATE, REFILL, REFILL_READY, REFILL_STOP,
    OPENING, SWIRL, SETTLE, TEAR, IDLE
}

/** Process-local flight recorder. No wall clock, free-form strings, disk writes or timers.
 * A record is self-contained even if earlier events have been evicted.
 */
class ReaderDiagnostics internal constructor(private val now: () -> Long) {
    private val events = ArrayDeque<Entry>(CAPACITY)
    private val origin = now()
    private data class Entry(val time: Long, val signal: ReaderSignal?, val decision: Decision?)
    private data class Decision(val input: ReaderInput, val state: ReaderState, val action: ReaderAction)

    internal fun signal(signal: ReaderSignal) = append(signal, null)
    internal fun decision(input: ReaderInput, state: ReaderState, action: ReaderAction) =
        append(null, Decision(input, state, action))

    @Synchronized private fun append(signal: ReaderSignal?, decision: Decision?) {
        val time = now() - origin
        // A single slider drag can interrupt playback on every MOVE. Keep the
        // first interruption without evicting the events that led to the drag.
        if (signal == ReaderSignal.INTERRUPT) {
            val last = events.lastOrNull()
            if (last?.signal == signal && time - last.time < 500L) return
        }
        if (events.size == CAPACITY) events.removeFirst()
        events.addLast(Entry(time, signal, decision))
    }

    internal fun snapshot(): List<String> {
        val copy = synchronized(this) { events.toList() }
        val first = copy.firstOrNull()?.time ?: 0L
        return copy.map { entry ->
            val payload = entry.decision?.let { "${it.input}:${it.state.encode()}:${it.action}" }
                ?: entry.signal.toString()
            "v1:${entry.time - first}:$payload"
        }
    }

    private fun ReaderState.encode(): String = listOf(
        active, slider, waiting, revealing, cooling, cached, visible, narrating, canPause
    ).joinToString("") { if (it) "1" else "0" } + pending.ordinal

    internal companion object {
        const val CAPACITY = 128
    }
}
