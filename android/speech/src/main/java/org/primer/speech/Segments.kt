package org.primer.speech

import primer.StoryWords

/** Decode endpoints are pauses, never a request to turn the page. */
internal class Segments {
    private var confirmed = ""
    private var shown = ""

    private fun join(text: String): String {
        require(text.length <= 240)
        return (confirmed + " " + text).trim().also { require(it.length <= 240) }
    }

    fun accept(words: String, endpoint: Boolean): String? {
        val combined = join(words)
        if (endpoint) confirmed = combined
        val preview = StoryWords.suggestion(combined).orEmpty()
        if (shown == preview) return null
        shown = preview
        return preview
    }

    fun finish(text: String) = StoryWords.suggestion(join(text))
}
