package primer

/** One authenticated physical event. Times and focus session use Android uptime. */
data class ButtonEvent(
    val action: Action,
    val downTime: Long,
    val eventTime: Long,
    val session: Long,
    /** Immediate physical predecessor designated by Android, or -1 for a fresh press. */
    val previousDown: Long,
    /** Last qualifying next DOWN, supplied on a short UP only. Otherwise -1. */
    val continueUntil: Long
) {
    enum class Action { DOWN, HELD, UP, CONFIRM, CANCEL }

    companion object {
        fun from(phase: String?, downTime: Long, eventTime: Long, session: Long,
                 previousDown: Long, continueUntil: Long) = ButtonEvent(
            when (phase) {
                "down" -> Action.DOWN
                "held" -> Action.HELD
                "up" -> Action.UP
                "confirm" -> Action.CONFIRM
                else -> Action.CANCEL
            }, downTime, eventTime, session, previousDown, continueUntil)
    }
}

/**
 * Main-thread detector for one side button. Forward every hardware event to onButtonEvent.
 * A tap-up is provisional. Only a confirmed tap should perform an irreversible action.
 * Holds require live physical samples. No application timer infers that a button is still down.
 */
class ButtonGestureDetector(
    private val listener: OnGestureListener,
    private val scheduler: Scheduler,
    private val configuration: Configuration = Configuration()
) {
    /** Handler operations plus SystemClock.uptimeMillis, replaceable in deterministic JVM tests. */
    interface Scheduler {
        fun uptimeMillis(): Long
        fun postAtTime(task: Runnable, uptimeMillis: Long)
        fun removeCallbacks(task: Runnable)
    }

    data class Configuration(
        val longPressTimeout: Long = FIRST_SAMPLE_MS,
        val veryLongPressTimeout: Long = 3000,
        val maxTapCount: Int = 3
    ) {
        init {
            require(longPressTimeout >= FIRST_SAMPLE_MS)
            require(veryLongPressTimeout > longPressTimeout)
            require(maxTapCount in 1..10)
        }
    }

    interface OnGestureListener {
        /** Return true to track this press. tapCount is the number of preceding short taps. */
        fun onDown(event: ButtonEvent): Boolean
        fun onSingleTapUp(event: ButtonEvent)
        fun onSingleTapConfirmed(event: ButtonEvent)
        fun onMultiTap(event: ButtonEvent, tapCount: Int)
        fun onMultiTapConfirmed(event: ButtonEvent, tapCount: Int)
        fun onLongPress(event: ButtonEvent, precedingTaps: Int)
        fun onHold(event: ButtonEvent, precedingTaps: Int)
        fun onVeryLongPress(event: ButtonEvent, precedingTaps: Int)
        fun onLongPressUp(event: ButtonEvent, precedingTaps: Int)
        fun onCancel()
    }

    open class SimpleOnGestureListener : OnGestureListener {
        override fun onDown(event: ButtonEvent) = false
        override fun onSingleTapUp(event: ButtonEvent) {}
        override fun onSingleTapConfirmed(event: ButtonEvent) {}
        override fun onMultiTap(event: ButtonEvent, tapCount: Int) {}
        override fun onMultiTapConfirmed(event: ButtonEvent, tapCount: Int) {}
        override fun onLongPress(event: ButtonEvent, precedingTaps: Int) {}
        override fun onHold(event: ButtonEvent, precedingTaps: Int) {}
        override fun onVeryLongPress(event: ButtonEvent, precedingTaps: Int) {}
        override fun onLongPressUp(event: ButtonEvent, precedingTaps: Int) {}
        override fun onCancel() {}
    }

    companion object {
        // Transport bounds only. The OS owns tap duration and continuation timing.
        private const val MAX_WINDOW_MS = 2000L
        private const val CONFIRM_EXPIRY_MS = 1000L
        const val DELIVERY_MS = 350L
        const val LEASE_MS = 2500L
        const val FIRST_SAMPLE_MS = 450L
    }

    var tapCount = 0
        private set
    private var session = -1L
    private var lastDown = -1L
    private var lastUp = -1L
    private var quietUntil = 0L
    private var origin = -1L
    private var predecessor = -1L
    private var release: ButtonEvent? = null
    private var lastEdge = -1L
    private var lease = -1L
    private var sampled = false
    private var held = false
    private var veryLong = false
    private var pending: Runnable? = null
    private var generation = 0L

    private fun unschedule() {
        generation++
        pending?.let(scheduler::removeCallbacks)
        pending = null
    }

    private fun clear() {
        unschedule()
        tapCount = 0
        origin = -1
        predecessor = -1
        release = null
        sampled = false
        held = false
        veryLong = false
    }

    /** Call when focus, page or reader eligibility changes. Repeated cancellation is harmless. */
    fun cancel() {
        val notify = tapCount != 0 || origin >= 0
        clear()
        if (notify) listener.onCancel()
    }

    private fun reject(): Boolean {
        cancel()
        return false
    }

    // A timeout may revoke a gesture, never start or complete one. At most one
    // expiry is scheduled per detector, none while idle.
    private fun expireAt(deadline: Long) {
        unschedule()
        lease = deadline
        val ticket = generation
        val expire = Runnable { if (ticket == generation) cancel() }
        pending = expire
        scheduler.postAtTime(expire, lease)
    }

    private fun confirm(up: ButtonEvent) {
        val count = tapCount
        clear()
        if (count == 1) listener.onSingleTapConfirmed(up)
        else listener.onMultiTapConfirmed(up, count)
    }

    /** Returns true if accepted, including provisional events awaiting confirmation. */
    fun onButtonEvent(event: ButtonEvent): Boolean {
        val now = scheduler.uptimeMillis()
        val down = event.downTime
        val at = event.eventTime
        // A late confirmation may belong to a visit or sequence that has already
        // been replaced. It must not disturb the current press, even on failure.
        if (event.action == ButtonEvent.Action.CONFIRM) {
            val up = release ?: return false
            if (up.session != event.session || up.downTime != down || up.previousDown != event.previousDown ||
                event.continueUntil != -1L || at <= up.continueUntil || at > now ||
                now - at > DELIVERY_MS || now >= lease) return false
            confirm(up)
            return true
        }
        // A policy cancellation belongs to a press, not to the entire view.
        if (event.action == ButtonEvent.Action.CANCEL && event.session == session &&
            down >= 0 && down < lastDown) return false
        if (event.session != session) {
            cancel()
            session = event.session
            lastDown = -1
            lastUp = -1
            quietUntil = 0
        }
        if (event.action == ButtonEvent.Action.CANCEL) {
            // Android can claim a prefix before its last DOWN reaches the app.
            // Discard that prefix and reject an eventual replay of its DOWN.
            if (down > session && down <= at && at <= now) lastDown = maxOf(lastDown, down)
            return reject()
        }
        if (session < 0 || down <= session ||
            at < down || at > now || now - at > DELIVERY_MS || event.previousDown < -1L ||
            (event.action != ButtonEvent.Action.UP && event.continueUntil != -1L)) return reject()
        if (event.action == ButtonEvent.Action.DOWN) {
            if (origin >= 0 && down >= lease) cancel()
            if (origin >= 0 || down <= lastUp || down <= lastDown || at != down || down < quietUntil)
                return reject()
            val up = release
            if (event.previousDown == -1L) {
                if (up != null) cancel()
            } else if (tapCount >= configuration.maxTapCount || up == null || up.downTime != event.previousDown ||
                down > up.continueUntil || now >= lease) return reject()
            release = null
            predecessor = event.previousDown
            lastDown = down
            origin = down
            lastEdge = at
            expireAt(at + LEASE_MS)
            if (!listener.onDown(event)) return reject()
            return true
        }
        if (origin != down || at < lastEdge || now >= lease ||
            event.previousDown != predecessor) return reject()
        if (event.action == ButtonEvent.Action.HELD) {
            val duration = at - down
            if (at == lastEdge || duration < FIRST_SAMPLE_MS ||
                (!sampled && duration - FIRST_SAMPLE_MS > DELIVERY_MS)) return reject()
            sampled = true
            lastEdge = at
            expireAt(at + LEASE_MS)
            if (duration < configuration.longPressTimeout) return true
            val ticket = generation
            if (!held) {
                held = true
                listener.onLongPress(event, tapCount)
            } else listener.onHold(event, tapCount)
            if (ticket == generation && !veryLong && duration >= configuration.veryLongPressTimeout) {
                veryLong = true
                listener.onVeryLongPress(event, tapCount)
            }
            return true
        }
        if (held) {
            if (event.continueUntil != -1L) return reject()
            lastUp = at
            val count = tapCount
            clear()
            listener.onLongPressUp(event, count)
            return true
        }
        if (sampled || event.continueUntil <= at || event.continueUntil - at > MAX_WINDOW_MS ||
            event.continueUntil > Long.MAX_VALUE - CONFIRM_EXPIRY_MS) return reject()
        expireAt(event.continueUntil + CONFIRM_EXPIRY_MS)
        release = event
        lastUp = at
        origin = -1
        val count = ++tapCount
        val ticket = generation
        if (count == 1) listener.onSingleTapUp(event) else listener.onMultiTap(event, count)
        if (ticket != generation) return true
        if (count > 1 && count == configuration.maxTapCount) {
            if (count >= 3) quietUntil = at + 1000
            confirm(event)
        }
        return true
    }
}
