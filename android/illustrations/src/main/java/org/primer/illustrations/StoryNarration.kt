package org.primer.illustrations

import java.io.File

/** Speech has an independent journal. Its queued work can outlive an active refill. */
internal class StoryNarration(
    private val archive: StoryArchive,
    private val speech: StorySpeech?,
    private val speechSession: (() -> (() -> Boolean))?
) {
    @Volatile var visit = Any()
        private set

    fun supersede() {
        visit = Any()
    }

    fun status(last: Int) = speech?.status(last) ?: ""

    fun load(n: Int, done: (File?) -> Unit) {
        if (!archive.isVisible(n) || speech == null) done(null) else speech.load(n, done)
    }

    fun sheetReady(ready: () -> Boolean, calls: RefillCalls?): () -> Boolean {
        // A page turn changes the foreground request token. Queued clips
        // stay valid for the same branch and reader session across turns.
        val branch = visit
        val session = speechSession?.invoke() ?: ready
        return { branch === visit && calls?.cancelled != true && session() }
    }

    fun start(n: Int, key: () -> String, ready: () -> Boolean, hidden: Boolean,
              calls: RefillCalls? = null, page: () -> StoryPage?) {
        if (speech == null) return
        try {
            page()?.let { speech.start(n, it.speech(), key, ready, directed = hidden, background = calls) }
        } catch (_: Exception) {
            // A missing clip pauses autoplay but leaves the picture readable.
        }
    }
}
