package org.primer.illustrations

import java.io.File
import java.math.BigInteger
import java.nio.file.Files
import java.security.MessageDigest
import java.util.Base64

/** One supervised run. Slot numbers are permanent, including after a crash or an app update. */
class MapleBook(parent: File, private val convert: (ByteArray) -> ByteArray,
                private val router: Router = Router(),
                private val writer: NextScene = NextScene(), val storyId: Int = 0) {
    companion object {
        fun measured(parent: File, storyId: Int, convert: (ByteArray) -> ByteArray, mark: (String) -> Unit): MapleBook {
            val transport = { path: String, body: ByteArray?, key: String? ->
                timedRequest(path, body, key, mark)
            }
            return MapleBook(parent, convert, Router(transport), NextScene(transport), storyId)
        }
    }

    val folder = storyFolder(storyId)
    private val seed = if (storyId % 2 == 0) SEED else MOSS_SEED
    private val dir = File(parent, folder).apply { check(isDirectory || mkdir()) }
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
        require(NextScene.isGenerated(scene) && (n != 0 || scene == seed))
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

    internal fun openSeed(jpeg: ByteArray) {
        check(storyId > 0 && count == 0)
        validate(jpeg)
        file(0, "scene").writeSafely(seed.toByteArray())
        file(0, "page").writeSafely(jpeg)
        val tag = "v2|0|$seed"
        val proof = digest(tag, jpeg)
        storage.syncDirectory()
        file(0, "commit").writeSafely(proof.toByteArray())
        storage.syncDirectory()
        pages = listOf(Page(seed, proof, tag))
    }

    private val stages = listOf("plan", "draw", "inspect")
    // A lost text call may have been charged. On the next explicit tap let Klein improvise
    // from the last image instead of replaying the request or resetting the story.
    private fun resolvePlan(n: Int) {
        val bill = file(n, "bill-plan")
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
            if (n < end && (n > 0 || storyId == 0)) {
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
        return "pages=$count pending=$pending spendMicros=$spend unknownPrices=$unknown"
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
            charge.writeSafely((if (amount == null) "unknown" else "done $amount").toByteArray())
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
        check(!ledger().pending)
        val needsDraw = !raw.exists() && !target.exists()
        val needsPlan = n > 0 && !sceneFile.exists()
        if (needsDraw || needsPlan) check(dir.usableSpace > 64L * 1024 * 1024)
        val reference = if (needsDraw && n > 0) page(n - 1) else null
        if (!sceneFile.exists()) {
            if (n == 0) sceneFile.writeSafely(seed.toByteArray())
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
        val tag = "v2|$n|$scene"
        val proof = digest(tag, jpeg)
        storage.syncDirectory()
        file(n, "commit").writeSafely(proof.toByteArray())
        storage.syncDirectory()
        pages = pages + Page(scene, proof, tag)
    }
}
