package org.primer.speech

import primer.ButtonGestureDetector
import primer.StoryWords

/** One authenticated speech gesture on one visible page. All times use Android uptime. */
class SpeechHold(
    private val anchor: Long,
    private val focus: Long,
    val token: Long,
    private val trigger: Trigger = Trigger.CLASSIFIED,
    private val timing: ButtonGestureDetector.Configuration = ButtonGestureDetector.Configuration()
) {
    companion object {
        private const val LEGACY_GAP_MS = 350L
        internal const val DELIVERY_MS = ButtonGestureDetector.DELIVERY_MS
        internal const val LEASE_MS = ButtonGestureDetector.LEASE_MS
    }
    enum class Trigger { CLASSIFIED, LINKED, DIRECT }
    private val raw = trigger != Trigger.CLASSIFIED

    enum class Effect { WAIT, LISTEN, FINALIZE, DISCARD }
    private var state = Effect.WAIT
    private var down = -1L
    private var lastEdge = -1L
    private var tappedAt = -1L
    val tapped get() = tappedAt >= 0L
    val tapDeadline get() = tappedAt + timing.deliveryMs

    // Touch dispatch can overtake the registered receiver carrying physical UP.
    // Only an UP which already happened at the first tap can use this grace.
    fun deferTap(at: Long, now: Long = at): Boolean {
        // The speech press is already down. A touch during the
        // hold threshold (or while the first HELD is in transit) cancels
        // speech as well. Never reinterpret this overlap as a page request.
        if (state == Effect.WAIT && down >= 0L) {
            discard()
            return true
        }
        if (!started) return false
        // A delayed touch that predates a delivered release must still cancel.
        // Consume it here so cancellation cannot become an ordinary paid tap.
        if (now >= deadline || at !in down..now || (finalizing && at < lastEdge)) {
            discard()
            return true
        }
        if (!tapped) tappedAt = at
        return true
    }

    @Volatile var deadline = -1L
        private set

    fun current(session: Long, visit: Long?) = focus >= 0 && anchor > focus &&
        focus == session && token == visit && state != Effect.DISCARD

    fun edge(phase: String?, first: Long, origin: Long, at: Long, now: Long,
             coldStart: Boolean = false): Effect {
        // A direct hold anchors to its own down. Linked holds use the verified
        // predecessor. Only the classified relay needs a local gap check.
        val validOrigin = when (trigger) {
            Trigger.DIRECT -> origin == anchor
            Trigger.LINKED -> origin > anchor
            Trigger.CLASSIFIED -> origin > anchor && origin - anchor <= LEGACY_GAP_MS
        }
        if (anchor <= focus || focus < 0 || anchor != first || !validOrigin ||
            at < origin || now < at || now - at > timing.deliveryMs || (down != -1L && origin != down)) return discard()
        if (raw && (at < lastEdge || (phase == "held" && at == lastEdge))) return discard()
        lastEdge = at
        state = when {
            phase == "down" && state == Effect.WAIT && down == -1L && at == origin -> {
                down = origin
                deadline = down + if (raw) timing.leaseMs else 8000L
                Effect.WAIT
            }
            phase == "start" && state == Effect.WAIT && down >= 0L && now < deadline &&
                at - down - timing.firstSampleMs in 0L..(if (raw) timing.deliveryMs else 0L) -> {
                if (raw) deadline = at + timing.leaseMs
                Effect.LISTEN
            }
            phase == "held" && raw && state == Effect.LISTEN && now < deadline -> {
                deadline = at + timing.leaseMs
                return Effect.WAIT
            }
            phase == "finish" && state == Effect.LISTEN && at - down >= timing.firstSampleMs &&
                (!tapped || at <= tappedAt) &&
                (raw || at - down < 8000L) && now < deadline -> {
                // Capture already ended at physical release. Allow extra time for a cold model.
                deadline = now + if (coldStart) 16000L else 4000L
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

/** A canceled microphone session can end before the physical press does.
 * Keep the button interval independent of capture and transient feedback. */
class SpeechPress {
    private var origin = -1L
    private var endExclusive = -1L

    fun reset() {
        origin = -1L
        endExclusive = -1L
    }

    // Called only for authenticated gesture events, after raw classification.
    fun edge(phase: String, down: Long, at: Long, raw: Boolean, leaseMs: Long = SpeechHold.LEASE_MS) {
        when (phase) {
            "down" -> {
                origin = down
                endExclusive = down + if (raw) leaseMs else 8000L
            }
            "start", "held" -> if (raw && down == origin && at in down until endExclusive) {
                endExclusive = at + leaseMs
            }
            "click", "finish" -> if (down == origin) endExclusive = minOf(endExclusive, at)
            else -> reset()
        }
    }

    fun contains(tap: Long) = origin >= 0 && tap in origin until endExclusive
}
