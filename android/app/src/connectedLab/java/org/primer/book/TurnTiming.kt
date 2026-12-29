package org.primer.book

import android.os.SystemClock

/** Only the last request's monotonic offsets, in memory. Never record touch locations. */
internal class TurnTiming(@Volatile var storyId: Int, @Volatile var page: Int) {
    private val start = SystemClock.elapsedRealtimeNanos()
    private val offsets = linkedMapOf<String, Long>()

    @Synchronized fun mark(stage: String): Boolean {
        if (stage in offsets || "commit" in offsets || offsets.size >= 40) return false
        offsets[stage] = (SystemClock.elapsedRealtimeNanos() - start) / 1000
        return true
    }

    @Synchronized fun summary() = "page=${page + 1} unit=us " +
        offsets.entries.joinToString(" ") { "${it.key}=${it.value}" }
}
