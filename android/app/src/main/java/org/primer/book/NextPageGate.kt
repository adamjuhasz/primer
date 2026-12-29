package org.primer.book

/** A foreground turn can trigger one bounded refill after its first visible
 * frame. This is deliberately transient: opening a book must not buy a page. */
internal class NextPageGate {
    private data class Visit(val story: Int, val page: Int, val session: Long)
    private var expected: Visit? = null
    @Volatile private var current: Visit? = null

    fun expect(story: Int, page: Int, session: Long) {
        expected = if (session >= 0) Visit(story, page, session) else null
    }

    fun visible(story: Int, page: Int, session: Long): Boolean {
        val visit = Visit(story, page, session)
        current = visit
        val next = expected ?: return false
        expected = null
        return visit == next
    }

    fun clear() {
        current = null
        expected = null
    }

    fun continuing(story: Int, session: Long, onPath: (Int) -> Boolean): Boolean {
        val visit = current ?: return false
        return visit.story == story && visit.session == session && onPath(visit.page)
    }

    fun stillVisible(story: Int, page: Int, session: Long) = current == Visit(story, page, session)
}
