package org.primer.illustrations

import java.io.File

internal fun storyFolder(id: Int): String {
    require(id >= 0)
    return if (id == 0) "maple-star-v1" else "story-$id"
}

/** Keep each generation journal isolated. Publish the new pointer only after the seed is durable. */
class StoryLibrary(private val root: File, private val create: (Int) -> MapleBook) {
    private val pointer = File(root, "active-story")
    @Volatile var current = create(if (pointer.exists()) pointer.inputStream().use {
        bounded(it, 10).decodeToString().toInt()
    } else 0)
        private set

    fun archive(id: Int): MapleBook {
        val active = current
        // A reset interrupted after billing can have a journal before it becomes visible.
        require(id >= 0 && id.toLong() <= active.storyId + 1L)
        if (id == active.storyId) return active
        check(File(root, storyFolder(id)).isDirectory)
        return create(id)
    }

    @Synchronized fun reset(key: () -> String, active: () -> Boolean, progress: (String) -> Unit = {}): Boolean {
        if (!active() || current.count == 0 || root.usableSpace < 64L * 1024 * 1024) return false
        val id = Math.incrementExact(current.storyId)
        val next = create(id)
        // Page zero always goes straight to Klein with only the new story's text.
        // A paid seed prepared before focus loss can be published without another POST.
        if (next.count == 0) next.advance(0, key, active, progress)
        check(next.count == 1)
        next.page(0)
        if (!active()) return false
        pointer.writeSafely(id.toString().toByteArray())
        current = next
        Book(root).syncDirectory()
        return true
    }
}
