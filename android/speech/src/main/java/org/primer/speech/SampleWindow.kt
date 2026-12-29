package org.primer.speech

/** Count only the current acoustic segment. A forced endpoint bounds native decoder state. */
internal class SampleWindow {
    enum class Update { NONE, PARTIAL, ENDPOINT, ROTATE }

    private var samples = 0
    private var nextPreview = 3200
    private var minimum = 4000
    val enough get() = minimum == 0
    val active get() = samples > 0

    fun advance(count: Int, endpoint: Boolean): Update {
        require(count in 1..800)
        samples += count
        minimum = maxOf(0, minimum - count)
        if (endpoint || samples >= 128000) {
            samples = 0
            nextPreview = 3200
            return if (endpoint) Update.ENDPOINT else Update.ROTATE
        }
        if (samples < nextPreview) return Update.NONE
        nextPreview += 3200
        return Update.PARTIAL
    }
}
