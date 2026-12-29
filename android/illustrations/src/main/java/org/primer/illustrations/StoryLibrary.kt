package org.primer.illustrations

import java.io.File
import java.nio.file.Files

internal fun storyFolder(id: Int): String {
    require(id >= 0)
    return if (id == 0) "maple-star-v1" else "story-$id"
}

// A skipped journal records the last published story for voice continuity.
internal fun skippedAfter(root: File, id: Int): Int? {
    val file = File(root, storyFolder(id)).resolve("0-skipped")
    if (Files.notExists(file.toPath())) return null
    return file.inputStream().use { bounded(it, 10) }.decodeToString().toInt().also { check(it in 0 until id) }
}

/** Keep each generation journal isolated. Publish the new pointer only after the seed is durable. */
class StoryLibrary(private val root: File, private val create: (Int) -> MapleBook) {
    private val pointer = File(root, "active-story")
    @Volatile var current = create(if (pointer.exists()) pointer.inputStream().use {
        bounded(it, 10).decodeToString().toInt()
    } else 0)
        private set

    @Volatile var resetStoryId = current.storyId
        private set

    fun archive(id: Int): MapleBook {
        val active = current
        // A reset interrupted after billing can have a journal before it becomes visible.
        require(id >= 0 && (id.toLong() <= active.storyId + 1L ||
            skippedAfter(root, id - 1) == active.storyId))
        if (id == active.storyId) return active
        check(File(root, storyFolder(id)).isDirectory)
        return create(id)
    }

    @Synchronized fun reset(key: () -> String, active: () -> Boolean, progress: (String) -> Unit = {}): Boolean {
        if (!active() || root.usableSpace < 64L * 1024 * 1024) return false
        // The initial setup can also exhaust both attempts. Leave story zero
        // intact and allow only an explicit reset to move on from that journal.
        if (current.count == 0 && (current.storyId != 0 || !current.rejectedOpening())) return false
        val previous = current.storyId
        var id = Math.incrementExact(previous)
        // Only a new explicit reset can advance past exhausted journals. Recover
        // older versions or a crash after the last receipt but before the marker.
        val next: MapleBook
        while (true) {
            if (!active()) return false
            val skipped = skippedAfter(root, id)
            if (skipped == null) {
                val candidate = create(id)
                if (!candidate.retireRejectedOpening(previous)) {
                    next = candidate
                    break
                }
            } else check(skipped == previous)
            id = Math.incrementExact(id)
        }
        resetStoryId = id
        // A paid seed prepared before focus loss can be published without another POST.
        if (next.count == 0) next.advance(0, key, active, progress)
        check(next.openingOnly())
        next.page(0)
        if (!active()) return false
        pointer.writeSafely(id.toString().toByteArray())
        current = next
        Book(root).syncDirectory()
        return true
    }
}
