package org.primer.book

internal interface PageNarration {
    val busy: Boolean
    fun play(page: Int)
    fun stop()
    fun release()
}

/** Main-thread state. Only a new visit can arm speech. Resume and redraw cannot. */
internal class NarrationSession {
    private var player: PageNarration? = null
    private var pending = false
    private var presented: Int? = null

    private var nextCue = 0L
    val busy get() = player != null && (pending || player?.busy == true)

    // A rejected tap never becomes a queued turn. Leave the next real tap available.
    fun hold(now: Long, cue: () -> Unit): Boolean {
        if (!busy) return false
        if (now >= nextCue) {
            nextCue = now + 1200L
            cue()
        }
        return true
    }

    fun bind(next: PageNarration?) {
        player?.release()
        player = next
    }

    fun visit() {
        stop()
        pending = true
    }

    fun present(page: Int) {
        if (pending) presented = page
    }

    fun drawn(page: Int) {
        if (presented != page) return
        pending = false
        presented = null
        player?.play(page)
    }

    fun stop() {
        pending = false
        presented = null
        player?.stop()
    }
}
