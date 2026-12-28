package org.primer.book

/** One main-thread turn. The result and the first animation frame can arrive in either order. */
internal class TurnSwirl(private val finish: (Boolean) -> Unit) : Runnable {
    private var started = false
    private var elapsed = false
    private var ready = false
    private var closed = false

    fun firstFrame(uptime: Long, schedule: (Runnable, Long) -> Unit) {
        if (closed || started || elapsed) return
        started = true
        schedule(this, uptime + 2_000L)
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

    fun cancel() { closed = true }

    private fun complete(success: Boolean) {
        if (closed) return
        closed = true
        finish(success)
    }
}
