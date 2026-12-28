package org.primer.illustrations

import java.io.File
import java.math.BigInteger
import java.nio.file.Files
import java.security.MessageDigest
import java.util.Base64

/** One supervised run. Slot numbers are permanent, including after a crash or an app update. */
class MapleBook internal constructor(parent: File, private val convert: (ByteArray) -> ByteArray,
                private val router: Router = Router(),
                private val writer: NextScene = NextScene(), val storyId: Int = 0,
                private val speech: StorySpeech? = null) {
    companion object {
        fun measured(parent: File, storyId: Int, convert: (ByteArray) -> ByteArray, mark: (String) -> Unit): MapleBook {
            val transport = { path: String, body: ByteArray?, key: String? ->
                timedRequest(path, body, key, mark)
            }
            return MapleBook(parent, convert, Router(transport), NextScene(transport), storyId,
                StorySpeech(File(parent, storyFolder(storyId)), storyId))
        }
    }

    val folder = storyFolder(storyId)
    private val seed = if (storyId % 2 == 0) SEED else MOSS_SEED
    private val dir = File(parent, folder).apply { check(isDirectory || mkdir()) }
    private val storage = Book(dir)
    private data class Page(val scene: String, val proof: String, val tag: String, val parent: Int)
    private fun file(n: Int, part: String) = File(dir, "$n-$part")
    private fun digest(tag: String, bytes: ByteArray): String {
        val hash = MessageDigest.getInstance("SHA-256")
        hash.update("$tag|".toByteArray())
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hash.digest(bytes))
    }
    private fun File.read(limit: Int) = inputStream().use { bounded(it, limit) }

    // Index only small metadata. Verify each JPEG on the decode worker as it is read.
    // Permanent archive slots can be far apart on the current path.
    private class Index(val pages: List<Page>) {
        val depths = IntArray(pages.size).also { depths ->
            for (i in 1 until pages.size) depths[i] = depths[pages[i].parent] + 1
        }
        val children = IntArray(pages.size) { -1 }.also { next ->
            for (i in 1 until pages.size) next[pages[i].parent] = i
        }
    }
    @Volatile private var index = Index(buildList {
        while (true) {
            val page = runCatching { metadata(size) }.getOrNull() ?: break
            add(page)
        }
    })
    private val pages get() = index.pages
    fun neighbor(slot: Int, forward: Boolean): Int? {
        val snapshot = index
        val page = snapshot.pages.getOrNull(slot) ?: return null
        return (if (forward) snapshot.children[slot] else page.parent).takeIf { it >= 0 }
    }

    private fun history(parent: Int): List<Int> {
        val snapshot = pages
        val scenes = mutableListOf<Int>()
        var slot = parent
        while (slot >= 0 && scenes.size < NextScene.HISTORY_SIZE) {
            scenes.add(slot)
            slot = snapshot[slot].parent
        }
        return scenes.asReversed()
    }

    val count get() = pages.size
    fun narration(n: Int, done: (File?) -> Unit) {
        if (n !in pages.indices || speech == null) done(null) else speech.load(n, done)
    }

    // Optional notes must never invalidate the earlier, image-only archive.
    // Bind them to the same scene and parent as the picture, even on a branch.
    private fun saveStory(n: Int, parent: Int, page: StoryPage) {
        val bytes = page.encode()
        require(bytes.size <= StoryPage.MAX_BYTES)
        val proof = digest("notes|" + tag(n, parent, page.scene), bytes)
        file(n, "story").writeSafely(proof.toByteArray() + bytes)
    }

    private fun story(n: Int, parent: Int, scene: String): StoryPage? = runCatching {
        val bytes = file(n, "story").read(43 + StoryPage.MAX_BYTES)
        val notes = bytes.copyOfRange(43, bytes.size)
        require(bytes.decodeToString(0, 43) == digest("notes|" + tag(n, parent, scene), notes))
        StoryPage.decode(notes).also { require(it.scene == scene) }
    }.getOrNull()

    private fun ancestor(n: Int): StoryPage {
        val page = pages[n]
        return story(n, page.parent, page.scene) ?: StoryPage.legacy(page.scene)
    }
    fun page(n: Int): ByteArray {
        val saved = pages[n]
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
        val snapshot = pages
        return (maxOf(0, snapshot.size - NextScene.HISTORY_SIZE) until snapshot.size).joinToString(" | ") {
            "${it + 1}=${snapshot[it].scene}"
        }
    }

    private fun metadata(n: Int): Page? {
        val legacy = file(n, "review")
        val commit = file(n, "commit")
        if (!legacy.exists() && !commit.exists()) return null
        val scene = file(n, "scene").read(256).decodeToString()
        require(NextScene.isGenerated(scene) && (n != 0 || scene == seed))
        require(file(n, "page").length() in 32..Book.MAX_PAGE.toLong())
        if (legacy.exists()) {
            require(!commit.exists())
            val (proof, json) = legacy.read(4096).decodeToString().split('\n', limit = 2)
            val tag = "$n|$scene|$json"
            require(digest(tag, file(n, "page").read(Book.MAX_PAGE)) == proof)
            require(legacyAccepted(json))
            return Page(scene, proof, tag, n - 1)
        }
        val proof = commit.read(43).decodeToString()
        require(proof.length == 43)
        val parent = parentOf(n)
        return Page(scene, proof, tag(n, parent, scene), parent)
    }

    // Old archives and ordinary forward turns have no branch marker.
    private fun parentOf(n: Int): Int {
        val marker = file(n, "parent")
        if (Files.notExists(marker.toPath())) return n - 1
        return marker.read(10).decodeToString().toInt().also { require(it >= 0 && it < n - 1) }
    }
    private fun tag(n: Int, parent: Int, scene: String) =
        if (parent == n - 1) "v2|$n|$scene" else "v3|$n|$parent|$scene"

    private val stages = listOf("plan", "retry", "draw", "inspect")
    // A lost text call may have been charged. On the next explicit tap let Klein improvise
    // from the last image instead of replaying the request or resetting the story.
    private fun receipt(cost: BigInteger?) = (if (cost == null) "unknown" else "done $cost").toByteArray()

    private fun resolvePlan(n: Int) {
        val retry = file(n, "bill-retry")
        val bill = if (retry.exists()) retry else file(n, "bill-plan")
        if (n == 0 || !bill.isFile || bill.read(64).decodeToString() != "pending") return
        check(!file(n,"bill-draw").exists() && !file(n,"bill-inspect").exists())
        val planned = file(n, "scene")
        if (!planned.exists()) {
            val next = "${character(seed)} discovers something unexpected that changes the adventure"
            planned.writeSafely(next.toByteArray())
            storage.syncDirectory()
        }
        bill.writeSafely("unknown".toByteArray())
        storage.syncDirectory()
    }

    // Rebuild once per process, then only scan the open slot. Completed slots are immutable.
    private val ledgerLock = Any()
    private var closed = 0
    private data class Charges(val micros: BigInteger, val unknown: Int, val pending: Boolean)
    private var settled = Charges(BigInteger.ZERO, 0, false)
    private fun ledger(): Charges = synchronized(ledgerLock) {
        val end = count
        var spend = settled.micros
        var unknown = settled.unknown
        var pending = false
        for (n in closed..end) {
            // Earlier resets stored local opening art without raw provider bytes or a bill.
            if (n < end && (n > 0 || storyId == 0 || file(n, "raw").exists())) {
                require(file(n, "bill-draw").isFile && (n == 0 || file(n, "bill-plan").isFile))
                if (file(n, "review").exists()) require(file(n, "bill-inspect").isFile)
            }
            for (part in stages) {
                val charge = file(n, "bill-$part")
                if (Files.notExists(charge.toPath())) continue
                val receipt = charge.read(64).decodeToString()
                when {
                    receipt.isEmpty() || receipt == "pending" -> pending = true
                    receipt == "unknown" -> unknown++
                    receipt.matches(Regex("done [0-9]{1,54}")) ||
                        (part == "plan" && receipt == "lost 1500") -> {
                        // Preserve historical amounts already booked by older releases.
                        spend += receipt.substringAfter(' ').toBigInteger()
                    }
                    else -> error("Invalid receipt")
                }
            }
            if (n < end && !pending) {
                settled = Charges(spend, unknown, false)
                closed = n + 1
            }
        }
        Charges(spend, unknown, pending)
    }

    fun status(): String {
        val (spend, unknown, pending) = ledger()
        return "pages=$count pending=$pending spendMicros=$spend unknownPrices=$unknown" +
            (speech?.status(count) ?: "")
    }

    private fun paid(n: Int, part: String, ready: () -> Boolean, call: (InferenceLog) -> BigInteger?) {
        check(n == count && !ledger().pending && ready())
        val charge = file(n, "bill-$part")
        check(charge.createNewFile())
        charge.writeSafely("pending".toByteArray())
        storage.syncDirectory()
        val log = InferenceLog(dir, n, part)
        val cost = try {
            val amount = call(log)
            log.checking("receipt")
            require(amount == null || amount.signum() >= 0)
            storage.syncDirectory()
            charge.writeSafely(receipt(amount))
            storage.syncDirectory()
            amount
        } catch (e: UnusableScene) {
            log.finish(e.micros, e)
            charge.writeSafely(receipt(e.micros))
            storage.syncDirectory()
            throw e
        } catch (e: Exception) {
            log.finish(null, e)
            throw e
        }
        log.finish(cost, null)
    }

    /** Worker only. Exactly one page per call, no generation from read, wake or restart. */
    fun advance(n: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) =
        advanceFrom(n, n - 1, key, ready, progress)

    @Synchronized fun advanceFrom(n: Int, parent: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) {
        check(n == count && ready())
        require(if (n == 0) parent == -1 else parent in 0 until n)
        val sceneFile = file(n, "scene")
        val raw = file(n, "raw")
        val target = file(n, "page")
        check(listOf("commit", "review", "bill-inspect").all { Files.notExists(file(n, it).toPath()) })
        // A discarded caption has no usable scene or drawing to reuse on a different branch.
        val planBill = file(n, "bill-plan")
        val retryBill = file(n, "bill-retry")
        val drawBill = file(n, "bill-draw")
        val empty = !sceneFile.exists() && !raw.exists() && !target.exists() && !drawBill.exists()
        if (n > 0 && empty && planBill.isFile && !retryBill.exists() &&
            planBill.read(64).decodeToString() == "pending") {
            InferenceLog.rejectedPlan(dir, n)?.let {
                planBill.writeSafely(receipt(it.micros))
                storage.syncDirectory()
            }
        }
        val discarded = empty && planBill.isFile && !retryBill.exists() &&
            planBill.read(64).decodeToString().let { it == "unknown" || it.startsWith("done ") }
        val started = !empty || retryBill.exists() || (planBill.exists() && !discarded)
        if (started) check(parentOf(n) == parent)
        resolvePlan(n)
        check(!ledger().pending)
        val needsDraw = !raw.exists() && !target.exists()
        val needsPlan = n > 0 && !sceneFile.exists()
        if (needsDraw || needsPlan) check(dir.usableSpace > 64L * 1024 * 1024)
        val reference = if (needsDraw && n > 0) page(parent) else null
        if (!started && parentOf(n) != parent) {
            val marker = file(n, "parent")
            if (parent == n - 1) Files.delete(marker.toPath())
            else marker.writeSafely(parent.toString().toByteArray())
            storage.syncDirectory()
        }
        if (!sceneFile.exists()) {
            if (n == 0) {
                if (speech != null) saveStory(n, parent, StoryPage.seed(seed))
                sceneFile.writeSafely(seed.toByteArray())
            }
            else {
                // The two independent journal slots cap paid text calls across process death.
                for (part in listOf("plan", "retry")) {
                    if (file(n, "bill-$part").exists()) continue
                    progress(if (part == "plan") "writing" else "retrying")
                    try {
                        paid(n, part, ready) { log ->
                            val slots = history(parent)
                            val plan = if (speech == null) {
                                writer.plan(key(), slots.map { pages[it].scene }, log, retry = part == "retry")
                            } else {
                                writer.planPage(key(), slots.map(::ancestor), log, retry = part == "retry",
                                    pageNumber = index.depths[parent] + 2)
                            }
                            log.checking("archive")
                            plan.page?.let { saveStory(n, parent, it) }
                            sceneFile.writeSafely(plan.scene.toByteArray())
                            plan.micros
                        }
                        break
                    } catch (_: UnusableScene) {
                        // No usable text. Try the remaining slot, then continue locally.
                    }
                }
                if (!sceneFile.exists()) {
                    val fallback = "${character(seed)} discovers something unexpected that changes the adventure"
                    sceneFile.writeSafely(fallback.toByteArray())
                    storage.syncDirectory()
                }
            }
        }
        val scene = sceneFile.read(256).decodeToString()
        require(NextScene.isGenerated(scene))
        if (needsDraw) {
            progress("drawing")
            paid(n, "draw", ready) { log ->
                // Launch speech once beside the paid image. Neither a speech failure
                // nor waiting for its bytes can delay publication of this picture.
                speech?.let { narrator ->
                    try {
                        story(n, parent, scene)?.let { narrator.start(n, it.speech(), key, ready) }
                    } catch (_: Exception) {
                        // A voice or storage failure leaves the picture readable.
                    }
                }
                val receipt = router.draw(key(), scene, null, reference, log)
                log.checking("archive")
                raw.writeSafely(receipt.image)
                log.image(receipt.image)
                log.checking("usage")
                receipt.cost?.toBigDecimal()?.toMicros()
            }
        }
        check(file(n, "bill-draw").isFile && (n == 0 || file(n, "bill-plan").isFile))
        progress("normalize")
        // Only reuse raw bytes with a settled receipt. An uncommitted JPEG can be incomplete.
        val jpeg = convert(raw.read(8 * 1024 * 1024))
        validate(jpeg)
        target.writeSafely(jpeg)
        progress("publish")
        val tag = tag(n, parent, scene)
        val proof = digest(tag, jpeg)
        storage.syncDirectory()
        file(n, "commit").writeSafely(proof.toByteArray())
        storage.syncDirectory()
        index = Index(pages + Page(scene, proof, tag, parent))
    }
}
