package org.primer.illustrations

import java.io.File
import java.math.RoundingMode
import java.nio.file.Files
import java.security.MessageDigest
import java.util.Base64

class BudgetPaused : IllegalStateException()

/** One supervised run. Slot numbers are permanent, including after a crash or an app update. */
class MapleBook(parent: File, private val convert: (ByteArray) -> ByteArray,
                private val router: Router = Router(),
                private val writer: NextScene = NextScene(), private val budget: Int = 10_000_000) {
    companion object {
        fun measured(parent: File, convert: (ByteArray) -> ByteArray, mark: (String) -> Unit): MapleBook {
            val transport = { path: String, body: ByteArray?, key: String? ->
                timedRequest(path, body, key, mark)
            }
            return MapleBook(parent, convert, Router(transport), NextScene(transport))
        }
    }

    private val dir = File(parent, "maple-star-v1").apply { check(isDirectory || mkdir()) }
    private val storage = Book(dir)
    private data class Page(val scene: String, val proof: String, val tag: String)
    private fun file(n: Int, part: String) = File(dir, "$n-$part")
    private fun digest(tag: String, bytes: ByteArray): String {
        val hash = MessageDigest.getInstance("SHA-256")
        hash.update("$tag|".toByteArray())
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hash.digest(bytes))
    }
    private fun File.read(limit: Int) = inputStream().use { bounded(it, limit) }

    // Index only small metadata. Verify each JPEG on the decode worker as it is read.
    @Volatile private var pages = buildList<Page> {
        while (true) {
            val page = runCatching { metadata(size) }.getOrNull() ?: break
            add(page)
        }
    }
    val count get() = pages.size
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
        return (maxOf(0, snapshot.size - 6) until snapshot.size).joinToString(" | ") {
            "${it + 1}=${snapshot[it].scene}"
        }
    }

    private fun metadata(n: Int): Page? {
        val legacy = file(n, "review")
        val commit = file(n, "commit")
        if (!legacy.exists() && !commit.exists()) return null
        val scene = file(n, "scene").read(256).decodeToString()
        require(NextScene.isGenerated(scene) && (n != 0 || scene == SEED))
        require(file(n, "page").length() in 32..Book.MAX_PAGE.toLong())
        if (legacy.exists()) {
            require(!commit.exists())
            val (proof, json) = legacy.read(4096).decodeToString().split('\n', limit = 2)
            val tag = "$n|$scene|$json"
            require(digest(tag, file(n, "page").read(Book.MAX_PAGE)) == proof)
            require(legacyAccepted(json))
            return Page(scene, proof, tag)
        }
        val proof = commit.read(43).decodeToString()
        require(proof.length == 43)
        return Page(scene, proof, "v2|$n|$scene")
    }

    private val stages = mapOf("plan" to PLAN_MICROS, "draw" to 8000, "inspect" to PLAN_MICROS)
    // A lost text call stays charged. On the next explicit tap let Klein improvise
    // from the last image instead of replaying the request or resetting the story.
    private fun resolvePlan(n: Int) {
        val bill = file(n, "bill-plan")
        if (n == 0 || !bill.isFile || bill.read(24).decodeToString() != "pending") return
        check(!file(n,"bill-draw").exists() && !file(n,"bill-inspect").exists())
        val planned = file(n, "scene")
        if (!planned.exists()) {
            val next = "Maple discovers something unexpected that changes the adventure"
            planned.writeSafely(next.toByteArray())
            storage.syncDirectory()
        }
        bill.writeSafely("lost $PLAN_MICROS".toByteArray())
        storage.syncDirectory()
    }

    // Rebuild once per process, then only scan the open slot. Completed slots are immutable.
    private val ledgerLock = Any()
    private var closed = 0
    private var settled = 0
    private fun ledger(): Pair<Int, Boolean> = synchronized(ledgerLock) {
        val end = count
        var spend = settled
        var pending = false
        for (n in closed..end) {
            if (n < end) {
                require(file(n, "bill-draw").isFile && (n == 0 || file(n, "bill-plan").isFile))
                if (file(n, "review").exists()) require(file(n, "bill-inspect").isFile)
            }
            for ((part, max) in stages) {
                val charge = file(n, "bill-$part")
                if (Files.notExists(charge.toPath())) continue
                val receipt = charge.read(24).decodeToString()
                if (receipt.isEmpty() || receipt == "pending") {
                    pending = true
                    spend += max
                } else {
                    require(receipt.matches(Regex("done [0-9]{1,4}")) || (part == "plan" && receipt == "lost $PLAN_MICROS"))
                    spend += receipt.substringAfter(' ').toInt().also { require(it in 0..max) }
                }
            }
            if (n < end && !pending) {
                settled = spend
                closed = n + 1
            }
        }
        return spend to pending
    }

    fun status(): String {
        val (spend, pending) = ledger()
        return "pages=$count pending=$pending spendMicros=$spend budgetMicros=$budget"
    }

    private fun paid(n: Int, part: String, ready: () -> Boolean, call: (InferenceLog) -> Int) {
        val (spent, pending) = ledger()
        val max = stages.getValue(part)
        check(n == count && !pending && ready())
        if (spent + max > budget) throw BudgetPaused()
        val charge = file(n, "bill-$part")
        check(charge.createNewFile())
        charge.writeSafely("pending".toByteArray())
        storage.syncDirectory()
        val log = InferenceLog(dir, n, part, max)
        val cost = try {
            val amount = call(log)
            log.checking("receipt")
            require(amount in 0..max)
            storage.syncDirectory()
            charge.writeSafely("done $amount".toByteArray())
            storage.syncDirectory()
            amount
        } catch (e: Exception) {
            log.finish(null, e)
            throw e
        }
        log.finish(cost, null)
    }

    /** Worker only. Exactly one page per call, no generation from read, wake or restart. */
    @Synchronized fun advance(n: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) {
        check(n == count && ready())
        val sceneFile = file(n, "scene")
        val raw = file(n, "raw")
        val target = file(n, "page")
        check(listOf("commit", "review", "bill-inspect").all { Files.notExists(file(n, it).toPath()) })
        resolvePlan(n)
        val (spent, pending) = ledger()
        check(!pending)
        val needsDraw = !raw.exists() && !target.exists()
        val needsPlan = n > 0 && !sceneFile.exists()
        val reserve = (if (needsDraw) 8000 else 0) + (if (needsPlan) PLAN_MICROS else 0)
        if (spent + reserve > budget) throw BudgetPaused()
        if (reserve > 0) check(dir.usableSpace > 64L * 1024 * 1024)
        val reference = if (needsDraw && n > 0) page(n - 1) else null
        if (!sceneFile.exists()) {
            if (n == 0) sceneFile.writeSafely(SEED.toByteArray())
            else {
                progress("writing")
                paid(n, "plan", ready) { log ->
                    val plan = writer.plan(key(), pages.takeLast(6).map { it.scene }, log)
                    log.checking("archive")
                    sceneFile.writeSafely(plan.scene.toByteArray())
                    plan.micros
                }
            }
        }
        val scene = sceneFile.read(256).decodeToString()
        require(NextScene.isGenerated(scene))
        if (needsDraw) {
            progress("drawing")
            paid(n, "draw", ready) { log ->
                val receipt = router.draw(key(), scene, null, reference, log)
                log.checking("archive")
                raw.writeSafely(receipt.image)
                log.image(receipt.image)
                log.checking("usage")
                receipt.cost?.toBigDecimal()?.movePointRight(6)
                    ?.setScale(0, RoundingMode.CEILING)?.intValueExact() ?: 8000
            }
        }
        check(file(n, "bill-draw").isFile && (n == 0 || file(n, "bill-plan").isFile))
        progress("normalize")
        // Only reuse raw bytes with a settled receipt. An uncommitted JPEG can be incomplete.
        val jpeg = convert(raw.read(8 * 1024 * 1024))
        validate(jpeg)
        target.writeSafely(jpeg)
        progress("publish")
        val tag = "v2|$n|$scene"
        val proof = digest(tag, jpeg)
        storage.syncDirectory()
        file(n, "commit").writeSafely(proof.toByteArray())
        storage.syncDirectory()
        pages = pages + Page(scene, proof, tag)
    }
}
