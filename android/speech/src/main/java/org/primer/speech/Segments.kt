package org.primer.speech

import primer.StoryWords

/** Acoustic endpoints include pauses and forced decoder rotations. Neither finishes a request. */
internal class Segments(private val rolling: Boolean = false) {
    private var confirmed = ""
    private var shown = ""
    private var rejected = false

    private fun join(text: String): String? {
        require(text.length <= 240)
        var window = (confirmed + " " + text).trim()
        if (!rolling) {
            require(window.length <= 240)
            return window
        }
        // A hypothesis can change. Only accept() at an endpoint commits this local calculation.
        while (window.length > 240 || window.count { it == ' ' } >= StoryWords.MAX_WORDS) {
            if (StoryWords.suggestion(window) != null) break // fillers do not count
            // Never discard an unapproved prefix to recover a valid suffix. Cut only
            // after a scene word, so a split cannot hide "at" before an address,
            // separate a quantity from its object or drop part of a request.
            val boundary = window.indices.firstOrNull { i ->
                if (window[i] != ' ' || i > 240) false else {
                    val prefix = window.substring(0, i)
                    StoryWords.suggestion(prefix.substringAfterLast(' ')) != null &&
                        StoryWords.suggestion(prefix) != null
                }
            } ?: return null
            window = window.substring(boundary + 1).trimStart()
        }
        return window
    }

    fun accept(words: String, endpoint: Boolean): String? {
        val combined = if (rejected) null else join(words)
        val preview = combined?.let(StoryWords::suggestion).orEmpty()
        if (endpoint) {
            // "I want a" or "can we" may span a pause. Keep that bounded prefix
            // for validation with the next segment. A failed retirement is final.
            rejected = combined == null
            confirmed = combined.orEmpty()
        }
        if (shown == preview) return null
        shown = preview
        return preview
    }

    // Keep the recognizer's wording for display only after the whole utterance passes.
    // SpeechHold.accept independently produces the normalized idea for the writer.
    fun finish(text: String): String? {
        if (rejected) return null
        return join(text)?.takeIf { StoryWords.suggestion(it) != null }
    }
}
