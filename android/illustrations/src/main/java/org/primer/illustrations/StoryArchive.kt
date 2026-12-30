package org.primer.illustrations

import java.io.File
import java.nio.file.Files
import java.security.MessageDigest
import java.util.Base64
import org.primer.illustrations.MapleBook.Companion.MAX_PLAN
import org.primer.illustrations.MapleBook.Companion.MAX_WINDOW

internal fun File.read(limit: Int) = inputStream().use { bounded(it, limit) }

internal data class ArchivePage(val scene: String, val proof: String, val tag: String, val parent: Int,
                                val draft: Boolean = false, val setEnd: Boolean = true)

// Index only small metadata. Verify each JPEG on the decode worker as it is read.
// Permanent archive slots can be far apart on the current path.
// A null slot is a discarded, unfinished draft. Keep its receipts and never
// reuse its number. An offered draft is accessible while the reader decodes
// it, but stays a draft on disk until the first visible frame.
internal class ArchiveIndex(val pages: List<ArchivePage?>, val offered: Int = -1) {
    val depths = IntArray(pages.size)
    val children = IntArray(pages.size) { -1 }
    val visibleLimit: Int
    val visibleCount: Int
    fun visible(n: Int) = pages.getOrNull(n)?.let { !it.draft || n == offered } == true
    init {
        var limit = 0
        var total = 0
        for (i in pages.indices) {
            val page = pages[i] ?: continue
            if (i > 0) depths[i] = depths[page.parent] + 1
            if (!visible(i)) continue
            limit = i + 1
            total++
            if (i == 0) continue
            val parent = requireNotNull(pages[i]).parent
            require(visible(parent))
            if (i != offered) children[parent] = i
        }
        visibleLimit = limit
        visibleCount = total
    }
}

internal data class StoryScript(val first: Int, val pages: List<StoryPage>, val privateText: Boolean) {
    fun endsAt(slot: Int) = slot - first == pages.lastIndex
}

/** Durable story files and verified metadata. MapleBook serializes publication on its monitor. */
internal class StoryArchive(parent: File, val storyId: Int) {
    val folder = storyFolder(storyId)
    val openingHero = heroes.keys.elementAt(storyId % heroes.size)

    fun validOpening(scene: String): Boolean {
        val legacy = if (storyId % 2 == 0) SEED else MOSS_SEED
        return scene == legacy || (NextScene.isPicture(scene) && character(scene) == openingHero)
    }

    val dir = File(parent, folder).apply { check(isDirectory || mkdir()) }
    private val storage = Book(dir)
    fun sync() = storage.syncDirectory()
    fun file(n: Int, part: String) = File(dir, "$n-$part")
    fun digest(tag: String, bytes: ByteArray): String {
        val hash = MessageDigest.getInstance("SHA-256")
        hash.update("$tag|".toByteArray())
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hash.digest(bytes))
    }

    @Volatile var index = ArchiveIndex(buildList<ArchivePage?> {
        var plan: StoryScript? = null
        while (true) {
            val n = size
            if (n > 0 && file(n, "abandoned").isFile) {
                require(file(n, "ahead").isFile && !file(n, "commit").exists())
                // A single marker on the invisible owner retires every cell,
                // including partially committed children of an interrupted split.
                repeat(maxOf(1, sheetSize(n))) { add(null) }
            } else {
                // Batch slots are reserved durably before dispatch. A process death can leave
                // holes or completed descendants of a hole. Never present or repurchase them.
                val batch = n > 0 && file(n, "batch").isFile
                val page = runCatching { metadata(n) }.getOrNull()
                if (batch && (page == null || get(page.parent) == null)) {
                    add(null)
                    continue
                }
                if (page == null) break
                if (n > 0 && get(page.parent)?.draft != false) {
                    if (!page.draft || get(page.parent) == null || !(batch || sheetMember(n))) break
                }
                // Read each authenticated plan once, while rebuilding the archive.
                // A missing or damaged journal must not prevent a picture from
                // opening, but it cannot authorize an automatic continuation.
                val owner = if (file(n, "bill-plan").isFile) runCatching { planOwner(n) }.getOrNull() else null
                if (owner == n) {
                    plan = runCatching { StoryScript(n, loadBatch(n, page.parent), false) }.getOrNull()
                }
                plan = plan?.takeIf {
                    owner == it.first && it.pages.getOrNull(n - it.first)?.scene == page.scene &&
                        (n == it.first || page.parent == n - 1)
                }
                add(page.copy(setEnd = plan?.endsAt(n) ?: true))
            }
        }
    })
        private set
    val pages get() = index.pages

    // All index mutations run under MapleBook's monitor. Never install a stale snapshot
    // from the drawing workers or expose a partial sheet to a concurrent reader.
    fun offerCached(parent: Int, current: () -> Boolean): Int? {
        val path = tail(index)
        if (path.size < 2 || path.first() != parent || !isVisible(parent)) return null
        val next = path[1]
        readPage(next)
        val offered = ArchiveIndex(pages, next)
        // Disk verification may outlive the visit. Leave the draft hidden for the next tap.
        if (!current()) return null
        index = offered
        return next
    }

    fun reserveBatchSlot(n: Int, from: Int) {
        check(!file(n, "batch").exists())
        // A marker survives even a crash between a POST and its receipt.
        reserveDraft(n, from)
        if (from != n - 1) file(n, "parent").writeSafely(from.toString().toByteArray())
        file(n, "batch").writeSafely(byteArrayOf(1))
        sync()
        index = ArchiveIndex(pages + listOf(null), index.offered)
    }

    fun completeBatchSlot(slot: Int, page: ArchivePage) {
        index = ArchiveIndex(pages.toMutableList().apply { set(slot, page) }, index.offered)
    }

    fun abandonDraft() {
        check(!file(count, "commit").exists() && !file(count, "review").exists())
        val abandoned = maxOf(1, sheetSize(count))
        file(count, "abandoned").writeSafely(byteArrayOf(1))
        sync()
        index = ArchiveIndex(pages + List(abandoned) { null })
    }

    fun offerDraft(n: Int) {
        if (pages[n]?.draft == true) index = ArchiveIndex(pages, n)
    }

    fun seen(n: Int) {
        if (index.offered != n || n < 0) return
        val page = requireNotNull(pages[n])
        check(page.draft && draftParent(n) == page.parent)
        Files.delete(file(n, "ahead").toPath())
        sync()
        index = ArchiveIndex(pages.toMutableList().apply { set(n, page.copy(draft = false)) })
    }

    fun appendSingle(n: Int, page: ArchivePage) {
        val published = pages + page
        index = ArchiveIndex(if (n == 0 && file(1, "batch").isFile) published + listOf(null) else published)
    }

    fun appendSheet(n: Int, cells: List<ArchivePage>) {
        check(count == n)
        index = ArchiveIndex(pages + cells, index.offered)
    }

    fun neighbor(slot: Int, forward: Boolean): Int? {
        val snapshot = index
        if (!snapshot.visible(slot)) return null
        val page = requireNotNull(snapshot.pages[slot])
        return (if (forward) snapshot.children[slot] else page.parent).takeIf { it >= 0 }
    }

    // Only a successful tap after the swirl can take the offered path. The
    // wheel follows the previously published branch until the first frame.
    fun turnTarget(parent: Int): Int? {
        val snapshot = index
        val offered = snapshot.offered
        return if (offered >= 0 && snapshot.pages[offered]?.parent == parent) offered
        else neighbor(parent, true) // resumed journal from an older version
    }

    fun history(parent: Int): List<Int> {
        val snapshot = pages
        val scenes = mutableListOf<Int>()
        var slot = parent
        while (slot >= 0 && scenes.size < NextScene.HISTORY_SIZE) {
            scenes.add(slot)
            slot = requireNotNull(snapshot[slot]).parent
        }
        return scenes.asReversed()
    }

    val count get() = pages.size
    val visibleLimit get() = index.visibleLimit
    fun isOffered(n: Int) = n >= 0 && index.offered == n
    fun isVisible(n: Int) = index.visible(n)
    /** Unknown slots and individual legacy pages require an explicit next turn. */
    fun isSetEnd(slot: Int): Boolean = index.pages.getOrNull(slot)?.setEnd != false
    // Snapshot only. The storage lane still verifies the actual page before offering it.
    fun hasPreview(parent: Int): Boolean {
        val path = tail(index)
        return path.size >= 2 && path.first() == parent
    }
    // Old readers could persist an offered draft before publishing its marker.
    // A sparse slot number never means "nearest lower number" on a branch.
    fun restorePosition(slot: Int): Int {
        val snapshot = index
        var cursor = slot
        repeat(MAX_WINDOW + 1) {
            val page = snapshot.pages.getOrNull(cursor) ?: return 0
            if (!page.draft) return cursor
            cursor = page.parent
        }
        return 0
    }

    // Optional notes must never invalidate the earlier, image-only archive.
    // Bind them to the same scene and parent as the picture, even on a branch.
    fun saveStory(n: Int, parent: Int, page: StoryPage) {
        val bytes = page.encode()
        require(bytes.size <= StoryPage.MAX_BYTES)
        val proof = digest("notes|" + tag(n, parent, page.scene), bytes)
        file(n, "story").writeSafely(proof.toByteArray() + bytes)
    }

    fun story(n: Int, parent: Int, scene: String): StoryPage? = runCatching {
        val bytes = file(n, "story").read(43 + StoryPage.MAX_BYTES)
        val notes = bytes.copyOfRange(43, bytes.size)
        require(bytes.decodeToString(0, 43) == digest("notes|" + tag(n, parent, scene), notes))
        StoryPage.decode(notes).also { require(it.scene == scene) }
    }.getOrNull()

    fun ancestor(n: Int): StoryPage {
        val page = requireNotNull(pages[n])
        return story(n, page.parent, page.scene) ?: StoryPage.legacy(page.scene)
    }
    fun page(n: Int): ByteArray {
        require(isVisible(n))
        return readPage(n)
    }
    fun readPage(n: Int): ByteArray {
        val saved = requireNotNull(pages[n])
        val data = file(n, "page").read(Book.MAX_PAGE)
        validate(data)
        require(digest(saved.tag, data) == saved.proof)
        return data
    }
    fun inferences(page: Int? = null): List<String> {
        val latest = count
        val range = if (page == null) maxOf(0, latest - 10)..latest else {
            require(page > 0 && page - 1 <= latest)
            (page - 1)..(page - 1)
        }
        return InferenceLog.rows(dir, range)
    }
    fun details(): String {
        val snapshot = index
        return snapshot.pages.indices.reversed().asSequence().filter(snapshot::visible)
            .take(NextScene.HISTORY_SIZE).toList().asReversed().joinToString(" | ") {
            "${it + 1}=${requireNotNull(snapshot.pages[it]).scene}"
        }
    }

    private fun metadata(n: Int): ArchivePage? {
        val legacy = file(n, "review")
        val commit = file(n, "commit")
        if (!legacy.exists() && !commit.exists()) return null
        val scene = file(n, "scene").read(256).decodeToString()
        require(NextScene.isGenerated(scene) && (n != 0 || validOpening(scene)))
        require(file(n, "page").length() in 32..Book.MAX_PAGE.toLong())
        if (legacy.exists()) {
            require(!commit.exists())
            val (proof, json) = legacy.read(4096).decodeToString().split('\n', limit = 2)
            val tag = "$n|$scene|$json"
            require(digest(tag, file(n, "page").read(Book.MAX_PAGE)) == proof)
            require(legacyAccepted(json))
            return ArchivePage(scene, proof, tag, n - 1)
        }
        val proof = commit.read(43).decodeToString()
        require(proof.length == 43)
        val parent = parentOf(n)
        val draft = draftParent(n)
        require(draft == null || draft == parent)
        return ArchivePage(scene, proof, tag(n, parent, scene), parent, draft != null)
    }

    // Old archives and ordinary forward turns have no branch marker.
    fun parentOf(n: Int): Int {
        val marker = file(n, "parent")
        if (Files.notExists(marker.toPath())) return n - 1
        return marker.read(10).decodeToString().toInt().also { require(it >= 0 && it < n - 1) }
    }
    fun tag(n: Int, parent: Int, scene: String) =
        if (parent == n - 1) "v2|$n|$scene" else "v3|$n|$parent|$scene"

    fun draftParent(n: Int): Int? {
        val marker = file(n, "ahead")
        if (Files.notExists(marker.toPath())) return null
        return marker.read(10).decodeToString().toInt().also { require(it in 0 until n) }
    }

    fun reserveDraft(n: Int, parent: Int, directed: Boolean = false) {
        // A pre-existing journal may belong to an older installed app. Never claim
        // it for speculation or silently overwrite a paid slot.
        check(listOf("ahead", "directed", "commit", "review", "abandoned", "parent", "scene", "raw",
            "page", "plan-set", "private", "bill-plan", "bill-retry", "bill-draw", "bill-inspect", "bill-speak")
            .all { Files.notExists(file(n, it).toPath()) })
        file(n, "ahead").writeSafely(parent.toString().toByteArray())
        // After a crash, an ordinary tap must not resume a failed voice request as
        // a generic fallback or re-log its unfinished illustration and narration.
        if (directed) file(n, "directed").writeSafely(byteArrayOf(1))
        storage.syncDirectory()
    }

    // Follow only the newest branch back to its last published page. An earlier
    // page always branches, even if a superseded hidden continuation still exists.
    fun tail(snapshot: ArchiveIndex): List<Int> {
        val result = mutableListOf<Int>()
        var slot = snapshot.pages.indexOfLast { it != null }
        while (slot >= 0 && result.size <= MAX_WINDOW) {
            val page = snapshot.pages[slot] ?: break
            result.add(slot)
            if (!page.draft) break
            slot = page.parent
        }
        return result.asReversed()
    }

    // Stage 4 can leave one uncommitted opening continuation behind.
    internal fun openingOnly() = count == 1 || (count == 2 && pages[1] == null && file(1, "batch").isFile) ||
        (count > 1 && count == sheetSize(0) && pages.drop(1).all { it?.draft == true })

    fun onContinuation(root: Int, page: Int): Boolean {
        val snapshot = index
        var cursor = page
        repeat(MAX_WINDOW + 1) {
            if (cursor == root) return true
            cursor = snapshot.pages.getOrNull(cursor)?.parent ?: return false
        }
        return false
    }

    fun planOwner(n: Int): Int {
        val bill = file(n, "bill-plan").read(64).decodeToString()
        if (!bill.startsWith("shared ")) return n
        return bill.substringAfter(' ').toInt().also { require(it >= 0 && n - it in 1 until MAX_PLAN) }
    }

    fun privateScript(first: Int) =
        file(first, "directed").isFile || file(first, "private").isFile

    fun loadBatch(first: Int, parent: Int): List<StoryPage> {
        val packed = file(first, "plan-set").read(43 + 64 * 1024)
        val body = packed.copyOfRange(43, packed.size)
        val result = StoryPage.decodeBatch(body)
        val binding = tag(first, parent, result.first().scene)
        require(packed.decodeToString(0, 43) == digest("batch|$storyId|$binding", body))
        return result
    }

    fun sheetSize(first: Int): Int {
        val marker = file(first, "sheet")
        if (Files.notExists(marker.toPath())) return 0
        return marker.read(2).decodeToString().toInt().also { require(it == 4 || it == 12 || it == 16) }
    }

    private fun sheetMember(n: Int): Boolean {
        if (sheetSize(n) > 0) return true
        val charge = file(n, "bill-draw")
        if (!charge.isFile) return false
        val value = charge.read(64).decodeToString()
        if (!value.startsWith("shared ")) return false
        val first = value.substringAfter(' ').toInt()
        return first in 0 until n && n - first < sheetSize(first) && file(first, "commit").isFile
    }

    fun publishJpeg(n: Int, parent: Int, scene: String, jpeg: ByteArray,
                            setEnd: Boolean, progress: (String) -> Unit): ArchivePage {
        validate(jpeg)
        file(n, "page").writeSafely(jpeg)
        progress("publish")
        val tag = tag(n, parent, scene)
        val proof = digest(tag, jpeg)
        storage.syncDirectory()
        file(n, "commit").writeSafely(proof.toByteArray())
        storage.syncDirectory()
        return ArchivePage(scene, proof, tag, parent, file(n, "ahead").isFile, setEnd)
    }
}
