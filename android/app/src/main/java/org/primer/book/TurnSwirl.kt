package org.primer.book

/** One main-thread turn. The result and the first animation frame can arrive in either order. */
internal class TurnSwirl(val automatic: Boolean = false, private val finish: (Boolean) -> Unit) : Runnable {
    companion object {
        const val RETURN_MS = 560L
        const val MIN_MS = 2_000L
    }
    val cancelled = java.util.concurrent.CompletableFuture<Unit>()
    private var started = false
    private var elapsed = false
    private var ready = false
    private var closed = false

    fun firstFrame(uptime: Long, schedule: (Runnable, Long) -> Unit) {
        if (closed || started || elapsed) return
        started = true
        // Hand off to decode in time for the return to count toward the two seconds.
        schedule(this, uptime + MIN_MS - RETURN_MS)
    }

    override fun run() {
        elapsed = true
        if (ready) complete(true)
    }

    fun result(success: Boolean) {
        if (ready || closed) return
        ready = success
        if (!success || elapsed) complete(success)
    }

    fun cancel() {
        closed = true
        cancelled.complete(Unit)
    }

    private fun complete(success: Boolean) {
        if (closed) return
        closed = true
        finish(success)
    }
}
