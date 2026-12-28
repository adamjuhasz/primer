package primer

/** Only count completed short presses in one focused, awake reader session. Times use uptime. */
class SideClicks {
    companion object {
        private const val SHORT_MS = 350L
        // The relay only sends completed presses. Allow a full gap and a full second press.
        const val SINGLE_DELAY_MS = 2 * SHORT_MS + 50L
    }

    val pendingSingle get() = count == 1
    private var session = -1L
    private var last = -1L
    private var count = 0
    private var quietUntil = 0L

    fun click(activeSince: Long, down: Long, up: Long, now: Long): Boolean {
        if (session != activeSince) {
            session = activeSince
            count = 0
        }
        if (activeSince < 0 || down <= activeSince || up < down || up - down > SHORT_MS ||
            up > now || now - up > 600 || down < quietUntil || down <= last) {
            count = 0
            return false
        }
        count = if (down - last > SHORT_MS) 1 else count + 1
        last = up
        if (count != 3) return false
        count = 0
        quietUntil = up + 1000
        return true
    }
}
