package org.primer.speech

import primer.StoryWords

/** One authenticated, completed short click on one visible page. All times use Android uptime. */
class DoubleHold(private val firstUp: Long, private val focus: Long, val token: Long) {
    companion object { internal const val DELIVERY_MS = 350L }
    enum class Effect { WAIT, LISTEN, FINALIZE, DISCARD }
    private var state = Effect.WAIT
    private var down = -1L
    var deadline = -1L
        private set

    fun current(session: Long, visit: Long?) = focus >= 0 && firstUp > focus &&
        focus == session && token == visit && state != Effect.DISCARD

    fun edge(phase: String?, first: Long, origin: Long, at: Long, now: Long,
             coldStart: Boolean = false): Effect {
        if (firstUp <= focus || focus < 0 || firstUp != first || origin - first !in 1..350 ||
            at < origin || now < at || now - at > DELIVERY_MS || (down != -1L && origin != down)) return discard()
        state = when {
            phase == "down" && state == Effect.WAIT && down == -1L && at == origin -> {
                down = origin
                deadline = down + 8000
                Effect.WAIT
            }
            phase == "start" && state == Effect.WAIT && down >= 0L && at - down == 450L &&
                now < deadline -> Effect.LISTEN
            phase == "finish" && state == Effect.LISTEN && at - down in 450..7999 &&
                now < deadline -> {
                // Only decoding may take longer on the first install. Capture has its own
                // immutable eight-second limit and ends at the physical release timestamp.
                deadline = now + if (coldStart) 16000 else 4000
                Effect.FINALIZE
            }
            else -> Effect.DISCARD
        }
        return state
    }

    val started get() = state == Effect.LISTEN || state == Effect.FINALIZE
    val finalizing get() = state == Effect.FINALIZE
    fun accept(text: String?, now: Long): String? {
        val accepted = state == Effect.FINALIZE && now < deadline
        discard()
        return if (accepted && text != null) StoryWords.suggestion(text) else null
    }

    fun discard(): Effect {
        state = Effect.DISCARD
        return state
    }
}
