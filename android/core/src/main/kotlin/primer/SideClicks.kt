package primer

/** Only count completed short presses in one focused, awake reader session. Times use uptime. */
class SideClicks {
    private var session = -1L
    private var last = -1L
    private var count = 0
    private var quietUntil = 0L

    fun click(activeSince: Long, down: Long, up: Long, now: Long): Boolean {
        if (session != activeSince) {
            session = activeSince
            count = 0
        }
        if (activeSince < 0 || down <= activeSince || up < down || up - down > 350 ||
            up > now || now - up > 600 || down < quietUntil || down <= last) {
            count = 0
            return false
        }
        count = if (down - last > 350) 1 else count + 1
        last = up
        if (count != 3) return false
        count = 0
        quietUntil = up + 1000
        return true
    }
}
