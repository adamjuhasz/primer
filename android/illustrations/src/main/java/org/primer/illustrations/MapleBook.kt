package org.primer.illustrations

import java.io.File
import java.math.RoundingMode
import java.nio.file.Files
import java.security.MessageDigest
import java.util.Base64

/** One supervised run. Slot numbers are permanent, including after a crash or an app update. */
class MapleBook(parent: File, private val convert: (ByteArray) -> ByteArray,
                private val vision: Vision = Vision(), private val router: Router = Router(),
                private val writer: NextScene = NextScene()) {
    companion object {
        fun measured(parent: File, convert: (ByteArray) -> ByteArray, mark: (String) -> Unit): MapleBook {
            val transport = { path: String, body: ByteArray?, key: String? ->
                timedRequest(path, body, key, mark)
            }
            return MapleBook(parent, convert, Vision(transport), Router(transport), NextScene(transport))
        }
    }

    private val dir = File(parent, "maple-star-v1").apply { check(isDirectory || mkdir()) }
    private val storage = Book(dir)
    private data class Page(val scene: String, val image: ByteArray, val verdict: Verdict)
    private fun file(n: Int, part: String) = File(dir, "$n-$part")
    private fun digest(tag: String, bytes: ByteArray): String {
        val hash = MessageDigest.getInstance("SHA-256")
        hash.update("$tag|".toByteArray())
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hash.digest(bytes))
    }
    private fun File.read(limit: Int) = inputStream().use { bounded(it, limit) }

    // Only published, validated JPEGs enter this snapshot. At most six compressed pages.
    @Volatile private var pages = buildList {
        for (n in 0 until PAGE_LIMIT) {
            val page = runCatching { load(n) }.getOrNull() ?: break
            add(page)
        }
    }
    val count get() = pages.size
    val limit get() = PAGE_LIMIT
    fun page(n: Int): ByteArray = pages[n].image.copyOf()
    fun inferences() = InferenceLog.rows(dir)
    fun details() = pages.mapIndexed { index, page -> "${index + 1}=${page.scene}" }.joinToString(" | ")

    private fun load(n: Int): Page? {
        val record = file(n, "review")
        if (Files.notExists(record.toPath())) return null
        val scene = file(n, "scene").read(256).decodeToString()
        require(NextScene.isGenerated(scene) && (n != 0 || scene == SEED))
        val jpeg = file(n, "page").read(Book.MAX_PAGE)
        validate(jpeg)
        val (proof, json) = record.read(4096).decodeToString().split('\n', limit = 2)
        require(proof == digest("$n|$scene|$json", jpeg))
        val verdict = Verdict.parse(json, legacy = true)
        return if (verdict.safe) Page(scene, jpeg, verdict) else null
    }

    private val stages = mapOf("plan" to REVIEW_MICROS, "draw" to 8000, "inspect" to REVIEW_MICROS)
    // A lost text-only plan can be abandoned at its full cost. No paid operation is
    // retried. Fill just this missing story beat with an unused local continuation.
    private fun resolvePlan(n: Int) {
        val bill = file(n, "bill-plan")
        if (n == 0 || !bill.isFile || bill.read(24).decodeToString() != "pending") return
        check(!file(n,"bill-draw").exists() && !file(n,"bill-inspect").exists())
        val planned = file(n, "scene")
        if (!planned.exists()) {
            val next = listOf("lifting up", "admiring", "carrying", "hugging", "holding out", "hopping with")
                .map { "$it a tiny golden star beneath a curling fern" }
                .first { option -> pages.none { it.scene == option } }
            require(NextScene.isGenerated(next))
            planned.writeSafely(next.toByteArray())
            storage.syncDirectory()
        }
        bill.writeSafely("lost $REVIEW_MICROS".toByteArray())
        storage.syncDirectory()
    }

    private fun ledger(): Pair<Int, Boolean> {
        var spend = 0
        var pending = false
        for (n in 0 until PAGE_LIMIT) for ((part, max) in stages) {
            val charge = file(n, "bill-$part")
            if (Files.notExists(charge.toPath())) continue
            val receipt = charge.read(24).decodeToString()
            if (receipt.isEmpty() || receipt == "pending") {
                pending = true
                spend += max
            } else {
                require(receipt.matches(Regex("done [0-9]{1,4}")) || (part == "plan" && receipt == "lost $REVIEW_MICROS"))
                spend += receipt.substringAfter(' ').toInt().also { require(it in 0..max) }
            }
        }
        return spend to pending
    }

    fun status(): String {
        val (spend, pending) = ledger()
        return "pages=$count/$limit pending=$pending spendMicros=$spend"
    }

    private fun paid(n: Int, part: String, ready: () -> Boolean, quote: Int? = null, call: (InferenceLog) -> Int) {
        val (spent, pending) = ledger()
        val max = stages.getValue(part)
        check(n in 0 until PAGE_LIMIT && !pending && spent + max <= 100_000 && ready())
        val charge = file(n, "bill-$part")
        check(charge.createNewFile())
        charge.writeSafely("pending".toByteArray())
        storage.syncDirectory()
        val log = InferenceLog(dir, n, part, max, quote)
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
        check(n == count && n < limit && ready())
        val sceneFile = file(n, "scene")
        val raw = file(n, "raw")
        val page = file(n, "page")
        resolvePlan(n)
        check(!ledger().second && Files.notExists(file(n,"review").toPath()))
        progress("pricing")
        vision.preflight()
        if (Files.notExists(sceneFile.toPath())) {
            if (n == 0) sceneFile.writeSafely(SEED.toByteArray())
            else {
                progress("writing")
                paid(n, "plan", ready) { log ->
                    val plan = writer.plan(key(), pages.map { it.scene }, log)
                    log.checking("archive")
                    sceneFile.writeSafely(plan.scene.toByteArray())
                    plan.micros
                }
            }
        }
        val scene = sceneFile.read(256).decodeToString()
        require(NextScene.isGenerated(scene))
        val anchor = pages.firstOrNull()?.image
        if (Files.notExists(raw.toPath()) && Files.notExists(page.toPath())) {
            progress("pricing-image")
            val quote = router.quote()
            progress("drawing")
            paid(n, "draw", ready, quote) { log ->
                val receipt = router.draw(key(), scene, pages.lastOrNull()?.verdict?.correction, pages.lastOrNull()?.image, log)
                log.checking("archive")
                raw.writeSafely(receipt.image)
                log.image(receipt.image)
                log.checking("quote")
                val cost = receipt.cost?.toBigDecimal()?.movePointRight(6)
                    ?.setScale(0, RoundingMode.CEILING)?.intValueExact() ?: quote
                require(cost in 0..quote)
                cost
            }
        }
        progress("normalize")
        if (Files.notExists(page.toPath())) {
            val jpeg = convert(raw.read(8 * 1024 * 1024))
            validate(jpeg)
            page.writeSafely(jpeg)
        }
        val jpeg = page.read(Book.MAX_PAGE)
        validate(jpeg)
        progress("screening")
        paid(n, "inspect", ready) { log ->
            val review = vision.inspect(key(), n, jpeg, anchor, scene, log)
            log.checking("archive")
            val json = review.verdict.encode()
            val proof = digest("$n|$scene|$json", jpeg)
            file(n, "review").writeSafely("$proof\n$json".toByteArray())
            review.micros
        }
        // Unsafe pages stay in the private archive, never a redraw or automatic retry.
        progress("publish")
        val accepted = load(n) ?: error("Withheld illustration")
        pages = pages + accepted
    }
}
