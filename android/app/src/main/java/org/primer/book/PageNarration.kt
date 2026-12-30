package org.primer.book

internal interface PageNarration {
    val busy: Boolean
    /** Only a natural playback completion can trigger the next page. */
    fun play(page: Int, completed: () -> Unit)
    fun stop()
    fun release()
}

/** Main-thread state. Only a new visit can arm speech. Resume and redraw cannot. */
internal class NarrationSession(
    private val setFinished: (Int) -> Unit = {},
    private val next: (Int) -> Unit = {}
) {
    private var player: PageNarration? = null
    private var pending = false
    private var presented: Int? = null
    private var lastInSet = false
    private var visitId = 0L
    private var autoplay = false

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
        visitId++
        player?.release()
        player = next
    }

    fun visit(autoplay: Boolean = false) {
        stop()
        this.autoplay = autoplay
        pending = true
    }

    val canPause get() = autoplay && busy

    fun pauseAfterPage(): Boolean {
        if (!canPause) return false
        autoplay = false
        return true
    }

    fun present(page: Int, lastInSet: Boolean = false) {
        if (!pending) return
        presented = page
        this.lastInSet = lastInSet
    }

    fun drawn(page: Int) {
        if (presented != page) return
        pending = false
        presented = null
        val ticket = visitId
        // Capture the published plan boundary for this visit. A refill can
        // finish during playback without authorizing another set to play.
        val finished = if (lastInSet) setFinished else next
        player?.play(page) {
            if (autoplay && visitId == ticket) {
                autoplay = false
                finished(page)
            }
        }
    }

    fun stop() {
        visitId++
        autoplay = false
        pending = false
        presented = null
        player?.stop()
    }
}
