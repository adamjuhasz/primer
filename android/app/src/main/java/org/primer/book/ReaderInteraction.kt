package org.primer.book

/** Main-thread writes. A worker may only compare its immutable ticket with the current visit.
 * Android key timestamps use uptime. Tap pacing includes time asleep (elapsed realtime).
 */
internal class ReaderSession {
    @Volatile var activeSince = -1L
        private set
    @Volatile var ticket = 0L
        private set
    private var resetSince = -1L
    private var nextTap = 0L

    fun focus(since: Long) { activeSince = since }
    fun invalidate(): Long = (++ticket)
    fun current(value: Long) = value == ticket
    fun cooling(now: Long) = now < nextTap
    fun manualTurn(now: Long) { nextTap = now + 2000 }
    fun beginReset() {
        resetSince = activeSince
        invalidate()
    }
    fun abandonReset() { resetSince = -1L }
    fun changedStory(now: Long): Boolean {
        invalidate()
        nextTap = maxOf(nextTap, now + 500)
        val play = activeSince >= 0 && activeSince == resetSince
        abandonReset()
        return play
    }
}

internal enum class ReaderInput { TAP, SIDE_TAP, SPEAK, RESET, AUTOPLAY, END_SET, FORWARD, BACKWARD }
internal enum class ReaderAction { IGNORE, CUE, ADVANCE, ARM, LISTEN, RESET, CONTINUE_PROMPT, CANCEL_AUTO, PAUSE, BROWSE }
internal enum class Pending { NONE, MANUAL, AUTOMATIC }

/** Snapshot of the live reader at input dispatch. No Android objects or story data. */
internal data class ReaderState(
    val active: Boolean,
    val slider: Boolean,
    val waiting: Boolean,
    val revealing: Boolean,
    val cooling: Boolean,
    val cached: Boolean,
    val visible: Boolean,
    val narrating: Boolean,
    val canPause: Boolean,
    val pending: Pending
)

/** Resolve priority once. Callers perform effects only after deciding on the main thread. */
internal object ReaderInteractionController {
    fun decide(input: ReaderInput, state: ReaderState): ReaderAction = with(state) {
        if (input == ReaderInput.BACKWARD || input == ReaderInput.FORWARD) {
            // The activity already consumed slider dismissal and gated lock/visibility.
            // A detent can pause even during decode or an incoming animation.
            return when {
                pending == Pending.AUTOMATIC -> ReaderAction.CANCEL_AUTO
                pending == Pending.MANUAL && input == ReaderInput.FORWARD -> ReaderAction.IGNORE
                canPause -> ReaderAction.PAUSE
                active && cached && narrating -> ReaderAction.CUE
                else -> ReaderAction.BROWSE
            }
        }
        if (!active || slider) return ReaderAction.IGNORE
        if ((input == ReaderInput.RESET || input == ReaderInput.TAP) && cached && narrating)
            return ReaderAction.CUE
        if (input == ReaderInput.RESET) return ReaderAction.RESET
        if (waiting || revealing) return ReaderAction.IGNORE
        when (input) {
            ReaderInput.END_SET -> ReaderAction.CONTINUE_PROMPT
            ReaderInput.AUTOPLAY -> ReaderAction.ADVANCE
            ReaderInput.TAP -> if (cooling) ReaderAction.IGNORE else ReaderAction.ADVANCE
            ReaderInput.SIDE_TAP -> if (cooling) ReaderAction.IGNORE else ReaderAction.ARM
            ReaderInput.SPEAK -> if (cooling || narrating || !visible || !cached)
                ReaderAction.IGNORE else ReaderAction.LISTEN
            else -> error("handled above")
        }
    }
}
