package primer

object RecoveryBudget {
    const val WINDOW_MS = 60_000L

    fun retryAfterMs(sameBoot: Boolean, start: Long, count: Int, now: Long): Long {
        if (!sameBoot) return 0L
        // Invalid same-boot records must not grant extra launches.
        if (start < 0 || now < start || count !in 0..3) return WINDOW_MS
        if (count < 3) return 0L
        return (WINDOW_MS - (now - start)).coerceAtLeast(0L)
    }
}
