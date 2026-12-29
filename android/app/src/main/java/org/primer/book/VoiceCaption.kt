package org.primer.book

/** Prepare labels once per change. The final caption belongs to the swirl, not the mic. */
internal class VoiceCaption<T>(private val label: (String) -> T) {
    private var waiting = false
    var lines: List<T> = emptyList()
        private set

    fun cue(text: String?) {
        if (!waiting) lines = if (text == null) emptyList() else listOf(label(text.takeLast(28)))
    }

    fun setWaiting(active: Boolean, transcript: String? = null) {
        waiting = active
        lines = if (!active || transcript.isNullOrBlank()) emptyList() else buildList {
            // The decoder bounds finals at 240 characters. Preserve leading words like “no”.
            var line = ""
            for (word in transcript.split(' ')) {
                if (word.isEmpty()) continue
                if (line.isNotEmpty() && line.length + 1 + word.length > 28) {
                    add(label(line))
                    line = ""
                }
                line = if (line.isEmpty()) word else "$line $word"
            }
            if (line.isNotEmpty()) add(label(line))
        }
    }
}
