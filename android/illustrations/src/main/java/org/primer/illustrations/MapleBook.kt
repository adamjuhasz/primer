package org.primer.illustrations

import java.io.File
import java.math.BigInteger
import java.nio.file.Files
import java.security.MessageDigest
import java.util.Base64
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/** One supervised run. Slot numbers are permanent, including after a crash or an app update. */
class MapleBook @JvmOverloads internal constructor(parent: File, private val convert: (ByteArray) -> ByteArray,
                private val router: Router = Router(),
                private val writer: NextScene = NextScene(), val storyId: Int = 0,
                private val speech: StorySpeech? = null,
                tenPages: Boolean = false,
                private val layout: SheetLayout? = null,
                private val split: (ByteArray, SheetLayout) -> List<ByteArray> = ::splitSheet,
                private val speechSession: (() -> (() -> Boolean))? = null) {
    // Keep old ten-page journals and the original single-image fixtures readable.
    private val planned = tenPages || layout != null
    companion object {
        const val BUFFER = StoryPage.BATCH_SIZE
        private const val MAX_PLAN = 16
        internal const val MAX_WINDOW = MAX_PLAN * 2
        const val REFILL_AT = 5
        private const val DRAW_LANES = 3

        fun measured(parent: File, storyId: Int, convert: (ByteArray) -> ByteArray,
                     speechSession: () -> (() -> Boolean), mark: (String) -> Unit): MapleBook {
            val transport = { path: String, body: ByteArray?, key: String? ->
                timedRequest(path, body, key, mark)
            }
            return MapleBook(parent, convert, Router(transport), NextScene(transport), storyId,
                StorySpeech(File(parent, storyFolder(storyId)), storyId), layout = SheetLayout.DEFAULT,
                speechSession = speechSession)
        }
    }

    val folder = storyFolder(storyId)
    private val openingHero = heroes.keys.elementAt(storyId % heroes.size)

    private fun validOpening(scene: String): Boolean {
        val legacy = if (storyId % 2 == 0) SEED else MOSS_SEED
        return scene == legacy || (NextScene.isPicture(scene) && character(scene) == openingHero)
    }

    // Only two priced, explicitly rejected responses exhaust a journal.
    // A saved batch can still repair a missing scene after an interrupted write.
    private fun exhausted(n: Int): Boolean {
        if (!file(n, "bill-retry").isFile || !Files.notExists(file(n, "scene").toPath()) ||
            !Files.notExists(file(n, "plan-set").toPath())) return false
        check(listOf("story", "raw", "page", "voice.mp3", "commit", "review", "bill-draw", "bill-speak", "bill-inspect")
            .all { Files.notExists(file(n, it).toPath()) })
        val rows = InferenceLog.rows(dir, n..n)
        check(rows.size == 2)
        for ((i, part) in listOf("plan", "retry").withIndex()) {
            val row = rows[i].toByteArray().json()
            check(row["page"].asInt == n + 1 && row["stage"].asString == part)
            val outcome = row["outcome"].asString
            val reason = row["finishReason"].asString
            check((reason == "stop" && outcome in setOf("failed-page", "failed-repeat", "failed-message")) ||
                (reason == "length" && outcome == "failed-finish"))
            val amount = file(n, "bill-$part").read(64).decodeToString()
            check(amount.matches(Regex("done [0-9]{1,54}")) &&
                amount == "done ${row["accountedMicrosUsd"].asString}")
        }
        return true
    }

    internal fun rejectedOpening() = count == 0 && exhausted(0)

    internal fun retireRejectedOpening(previous: Int): Boolean {
        if (!rejectedOpening()) return false
        file(0, "skipped").writeSafely(previous.toString().toByteArray())
        storage.syncDirectory()
        return true
    }

    private fun priorOpenings() = buildList {
        add(SEED)
        add(MOSS_SEED)
        for (id in maxOf(0, storyId - 12) until storyId) {
            val file = File(dir.parentFile, storyFolder(id)).resolve("0-scene")
            runCatching { file.read(256).decodeToString() }.getOrNull()?.let { add(it) }
        }
    }

    private fun fallback() = "${character(requireNotNull(pages[0]).scene)} discovers something unexpected that changes the adventure"
    private val dir = File(parent, folder).apply { check(isDirectory || mkdir()) }
    private val storage = Book(dir)
    private data class Page(val scene: String, val proof: String, val tag: String, val parent: Int,
                            val draft: Boolean = false, val setEnd: Boolean = true)
    private fun file(n: Int, part: String) = File(dir, "$n-$part")
    private fun digest(tag: String, bytes: ByteArray): String {
        val hash = MessageDigest.getInstance("SHA-256")
        hash.update("$tag|".toByteArray())
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hash.digest(bytes))
    }
    private fun File.read(limit: Int) = inputStream().use { bounded(it, limit) }

    // Index only small metadata. Verify each JPEG on the decode worker as it is read.
    // Permanent archive slots can be far apart on the current path.
    // A null slot is a discarded, unfinished draft. Keep its receipts and never
    // reuse its number. An offered draft is accessible while the reader decodes
    // it, but stays a draft on disk until the first visible frame.
    private class Index(val pages: List<Page?>, val offered: Int = -1) {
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
    @Volatile private var index = Index(buildList<Page?> {
        var plan: Script? = null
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
                    plan = runCatching { Script(n, loadBatch(n, page.parent), false) }.getOrNull()
                }
                plan = plan?.takeIf {
                    owner == it.first && it.pages.getOrNull(n - it.first)?.scene == page.scene &&
                        (n == it.first || page.parent == n - 1)
                }
                add(page.copy(setEnd = plan?.endsAt(n) ?: true))
            }
        }
    })
    private val pages get() = index.pages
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

    private fun history(parent: Int): List<Int> {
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
    fun narration(n: Int, done: (File?) -> Unit) {
        if (!isVisible(n) || speech == null) done(null) else speech.load(n, done)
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
        val page = requireNotNull(pages[n])
        return story(n, page.parent, page.scene) ?: StoryPage.legacy(page.scene)
    }
    fun page(n: Int): ByteArray {
        require(isVisible(n))
        return readPage(n)
    }
    private fun readPage(n: Int): ByteArray {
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

    private fun metadata(n: Int): Page? {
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
            return Page(scene, proof, tag, n - 1)
        }
        val proof = commit.read(43).decodeToString()
        require(proof.length == 43)
        val parent = parentOf(n)
        val draft = draftParent(n)
        require(draft == null || draft == parent)
        return Page(scene, proof, tag(n, parent, scene), parent, draft != null)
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
            val next = fallback()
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
        // The worker publishes the active job before increasing the slot count.
        // Read the count first so a concurrent reservation cannot look abandoned.
        val end = count
        val open = filling
        var spend = settled.micros
        var unknown = settled.unknown
        var pending = false
        for (n in closed..end) {
            // Earlier resets stored local opening art without raw provider bytes or a bill.
            val abandoned = n < end && pages[n] == null && (open == null || n < open.first)
            if (n < end && pages[n] != null && (n > 0 || storyId == 0 || file(n, "raw").exists())) {
                require(file(n, "bill-draw").isFile && (n == 0 || file(n, "bill-plan").isFile))
                if (file(n, "review").exists()) require(file(n, "bill-inspect").isFile)
            }
            for (part in stages) {
                val charge = file(n, "bill-$part")
                if (Files.notExists(charge.toPath())) continue
                val receipt = charge.read(64).decodeToString()
                when {
                    receipt.isEmpty() || receipt == "pending" -> if (abandoned) unknown++ else pending = true
                    receipt == "unknown" -> unknown++
                    part in setOf("draw", "plan") && receipt.startsWith("shared ") -> {
                        // Each writer and sheet is charged exactly once at its first cell.
                        val owner = receipt.substringAfter(' ').toInt()
                        check(owner >= 0 && n - owner in 1 until MAX_PLAN && file(owner, "bill-$part").isFile)
                        if (part == "plan") check(file(owner, "plan-set").isFile)
                        else check(n - owner < sheetSize(owner))
                    }
                    receipt.matches(Regex("done [0-9]{1,54}")) ||
                        (part == "plan" && receipt == "lost 1500") -> {
                        // Preserve historical amounts already booked by older releases.
                        spend += receipt.substringAfter(' ').toBigInteger()
                    }
                    else -> error("Invalid receipt")
                }
            }
            if (n < end && !pending && (open == null || n < open.first)) {
                settled = Charges(spend, unknown, false)
                closed = n + 1
            }
        }
        Charges(spend, unknown, pending)
    }

    fun status(): String {
        val (spend, unknown, pending) = ledger()
        val snapshot = index
        val tail = tail(snapshot)
        val extra = if (tail.size > 1) " readyFrom=${tail.first() + 1} buffered=${tail.size - 1}" else ""
        // Audio for every cell can be billed before the sheet commits a single page.
        val open = snapshot.pages.size
        val lastSpeech = open + (sheetSize(open) - 1).coerceAtLeast(0)
        return "pages=${snapshot.visibleCount} pending=$pending spendMicros=$spend unknownPrices=$unknown" +
            (speech?.status(lastSpeech) ?: "") + extra
    }

    private fun paid(n: Int, part: String, ready: () -> Boolean, directed: Boolean,
                     batch: Boolean = false, reference: Int = parentOf(n), call: (InferenceLog) -> BigInteger?) {
        if (batch) check(n in checkNotNull(filling).first until count && pages[n] == null)
        else check(n == count && !ledger().pending)
        check(ready())
        val charge = file(n, "bill-$part")
        check(charge.createNewFile())
        charge.writeSafely("pending".toByteArray())
        storage.syncDirectory()
        val log = InferenceLog(dir, n, part, reference, if (directed) ready else null)
        val cost = try {
            val amount = call(log)
            log.checking("receipt")
            require(amount == null || amount.signum() >= 0)
            storage.syncDirectory()
            charge.writeSafely(receipt(amount))
            storage.syncDirectory()
            amount
        } catch (e: VoiceCanceledBeforeSend) {
            log.finish(BigInteger.ZERO, e)
            charge.writeSafely(receipt(BigInteger.ZERO))
            storage.syncDirectory()
            throw e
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

    private fun draftParent(n: Int): Int? {
        val marker = file(n, "ahead")
        if (Files.notExists(marker.toPath())) return null
        return marker.read(10).decodeToString().toInt().also { require(it in 0 until n) }
    }

    private fun reserveDraft(n: Int, parent: Int, directed: Boolean = false) {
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
    private fun tail(snapshot: Index): List<Int> {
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

    private class Refill(val first: Int, val root: Int, val tip: Int, val speechVisit: Any) {
        val calls = RefillCalls()
        val failed = AtomicBoolean()
        var changed = CompletableFuture<Unit>()
        fun notifyReaders() {
            val previous = changed
            changed = CompletableFuture()
            previous.complete(Unit)
        }
    }
    @Volatile private var filling: Refill? = null
    // Queued narration can outlive the drawing pool and its active refill.
    @Volatile private var speechVisit = Any()

    // Stage 4 can leave one uncommitted opening continuation behind.
    internal fun openingOnly() = count == 1 || (count == 2 && pages[1] == null && file(1, "batch").isFile) ||
        (count > 1 && count == sheetSize(0) && pages.drop(1).all { it?.draft == true })

    // No disk, network or journal lock on the input thread. An in-flight
    // speculative POST may still be charged. Its slot is never reused.
    fun supersedeWindow() {
        speechVisit = Any()
        filling?.calls?.cancel()
    }

    fun onContinuation(root: Int, page: Int): Boolean {
        val snapshot = index
        var cursor = page
        repeat(MAX_WINDOW + 1) {
            if (cursor == root) return true
            cursor = snapshot.pages.getOrNull(cursor)?.parent ?: return false
        }
        return false
    }

    /** Disk lane. Wait only for the requested slot, never for the rest of a refill. */
    fun awaitCached(parent: Int, cancelled: CompletableFuture<Unit> = CompletableFuture(),
                    current: () -> Boolean): Int? {
        var waitingFor: Refill? = null
        while (!cancelled.isDone && current()) {
            val change = synchronized(this) {
                if (cancelled.isDone) return null
                offerCached(parent) { current() && !cancelled.isDone }?.let { return it }
                // An uncertain charge must never turn the SAME tap into another POST.
                check(waitingFor?.failed?.get() != true)
                val job = filling ?: return null
                if (!onContinuation(job.root, parent) || tail(index).lastOrNull() != parent) return null
                waitingFor = job
                job.changed
            }
            CompletableFuture.anyOf(cancelled, change).get(180, TimeUnit.SECONDS)
        }
        return null
    }

    @Synchronized private fun offerCached(parent: Int, current: () -> Boolean): Int? {
        val path = tail(index)
        if (path.size < 2 || path.first() != parent || !isVisible(parent)) return null
        val next = path[1]
        readPage(next)
        val offered = Index(pages, next)
        // Disk verification may outlive the visit. Leave the draft hidden for the next tap.
        if (!current()) return null
        index = offered
        return next
    }

    // The visible plan sets a fixed high-water mark. Completing a background
    // sheet cannot move that boundary or recursively schedule another plan.
    fun prepareWindow(parent: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) {
        prepareWindow(parent, key, ready, {}, progress)
    }

    fun prepareWindow(parent: Int, key: () -> String, ready: () -> Boolean, started: () -> Unit,
                      progress: (String) -> Unit) {
        if (layout != null) return prepareSheets(layout, parent, key, ready, started, progress)
        val job: Refill
        val missing: Int
        synchronized(this) {
            val path = tail(index)
            if (filling != null || path.firstOrNull() != parent || !isVisible(parent) ||
                path.size - 1 > REFILL_AT || draftParent(count) != null ||
                ledger().pending || !ready()) return
            missing = BUFFER - (path.size - 1)
            job = Refill(count, parent, path.last(), speechVisit)
            filling = job
        }
        val pool = Executors.newFixedThreadPool(DRAW_LANES)
        val flights = ArrayDeque<java.util.concurrent.Future<*>>()
        val completed = mutableMapOf<Int, Page>()
        var publish = job.first
        val active = { !job.failed.get() && !job.calls.cancelled && ready() }
        try {
            started()
            val history = history(job.tip).map(::ancestor).toMutableList()
            val depth = index.depths[job.tip]
            var script = if (planned) continuation(job.tip, job.first) else null
            val available = script?.let { it.first + BUFFER - job.first } ?: BUFFER
            for (offset in 0 until minOf(missing, available)) {
                if (flights.size == DRAW_LANES) flights.removeFirst().get()
                if (!active() || dir.usableSpace < 96L * 1024 * 1024) break
                val n = job.first + offset
                val from = if (offset == 0) job.tip else n - 1
                val anchor = synchronized(this) {
                    check(count == n)
                    check(!file(n, "batch").exists())
                    // A marker survives even a crash between a POST and its receipt.
                    reserveDraft(n, from)
                    if (from != n - 1) file(n, "parent").writeSafely(from.toString().toByteArray())
                    file(n, "batch").writeSafely(byteArrayOf(1))
                    storage.syncDirectory()
                    index = Index(pages + listOf(null), index.offered)
                    if (publish == job.first) job.tip else publish - 1
                }
                val plan = if (planned) {
                    if (script == null) {
                        progress("writing")
                        script = job.calls.scope {
                            newBatch(n, from, history, depth + 2, key, active, null, background = true)
                        }
                        script.pages.first()
                    } else {
                        share(n, from, script)
                    }
                } else {
                    // Historical one-page comparison mode for the host fixtures.
                    progress("writing")
                    job.calls.scope {
                        planDraft(n, from, key, active, history.takeLast(NextScene.HISTORY_SIZE), depth + offset + 2)
                    }.also { history.add(it) }
                }
                val hideText = script?.privateText == true
                val setEnd = script?.endsAt(n) ?: true
                if (!active()) break
                try {
                    // Failed draws stop the refill, but the already published prefix
                    // still needs its voice. Holes and orphaned descendants stay null.
                    val speechReady = {
                        job.speechVisit === speechVisit && !job.calls.cancelled && ready() &&
                            (!job.failed.get() || pages.getOrNull(n) != null)
                    }
                    speech?.start(n, plan.speech(), key, speechReady, directed = hideText, background = job.calls)
                } catch (_: Exception) {
                    // A damaged voice journal must not throw away a usable story and picture.
                }
                flights.addLast(pool.submit {
                    try {
                        val ref = readPage(anchor)
                        paid(n, "draw", active, hideText, batch = true, reference = anchor) { log ->
                            val receipt = job.calls.scope { router.draw(key(), plan.scene, null, ref, log) }
                            log.checking("archive")
                            file(n, "raw").writeSafely(receipt.image)
                            log.image(receipt.image)
                            receipt.cost?.toBigDecimal()?.toMicros()
                        }
                        val page = commitPicture(n, from, plan.scene, setEnd) {}
                        synchronized(this) {
                            completed[n] = page
                            // Ordered publication keeps the first page usable even when the
                            // following writer or draw takes much longer.
                            while (true) {
                                val next = completed.remove(publish) ?: break
                                val slot = publish++
                                index = Index(pages.toMutableList().apply { set(slot, next) }, index.offered)
                                job.notifyReaders()
                            }
                        }
                    } catch (e: Exception) {
                        job.failed.set(true)
                        throw e
                    }
                })
            }
        } catch (e: Exception) {
            job.failed.set(true)
            throw e
        } finally {
            pool.shutdown()
            try {
                for (flight in flights) runCatching { flight.get() }.onFailure { job.failed.set(true) }
            } finally {
                synchronized(this) {
                    filling = null
                    job.notifyReaders()
                }
            }
        }
        check(!job.failed.get())
    }

    private fun prepareSheets(grid: SheetLayout, parent: Int, key: () -> String,
                              ready: () -> Boolean, started: () -> Unit, progress: (String) -> Unit) {
        val job: Refill
        val limit: Int
        synchronized(this) {
            val path = tail(index)
            if (filling != null || path.firstOrNull() != parent || !isVisible(parent) ||
                ledger().pending || !ready()) return
            // A split may have been interrupted after delivery. Reuse only a
            // settled raw sheet for this exact continuation. Never replay a POST.
            val reserved = draftParent(count)
            if (reserved != null && (reserved != path.last() || sheetSize(count) != grid.cells ||
                    !file(count, "raw").isFile || !file(count, "bill-draw").isFile ||
                    !file(count, "scene").isFile || file(count, "directed").exists())) return
            val owner = if (file(parent, "bill-plan").isFile) planOwner(parent) else parent
            limit = if (sheetSize(owner) == grid.cells) {
                require(parent - owner in 0 until grid.batchSize)
                Math.addExact(owner, 2 * grid.batchSize)
            } else {
                // Read out any legacy drafts before buying the first whole set.
                if (path.size > 1) return
                Math.addExact(count, grid.batchSize)
            }
            if (count >= limit || (limit - count) % grid.cells != 0) return
            job = Refill(count, parent, path.last(), speechVisit)
            filling = job
        }
        val active = { !job.calls.cancelled && job.speechVisit === speechVisit && ready() }
        try {
            started()
            var tip = job.tip
            while (count < limit && active() && dir.usableSpace >= 96L * 1024 * 1024) {
                val first = count
                if (draftParent(first) == null) reserveDraft(first, tip)
                generate(first, tip, key, active, progress, null, job)
                check(count == first + grid.cells)
                tip = count - 1
            }
        } catch (error: Exception) {
            job.failed.set(true)
            throw error
        } finally {
            synchronized(this) {
                filling = null
                job.notifyReaders()
            }
        }
    }

    private data class Script(val first: Int, val pages: List<StoryPage>, val privateText: Boolean) {
        fun endsAt(slot: Int) = slot - first == pages.lastIndex
    }

    private fun planOwner(n: Int): Int {
        val bill = file(n, "bill-plan").read(64).decodeToString()
        if (!bill.startsWith("shared ")) return n
        return bill.substringAfter(' ').toInt().also { require(it >= 0 && n - it in 1 until MAX_PLAN) }
    }

    // An old single-page archive has no plan-set. A branch, cancelled slot or
    // lost drawing must never supply story notes to a different continuation.
    private fun continuation(tip: Int, next: Int): Script? {
        if (tip < 0 || tip != next - 1 || !file(tip, "bill-plan").isFile) return null
        val first = planOwner(tip)
        if (next - first >= MAX_PLAN) return null
        val source = file(first, "plan-set")
        if (Files.notExists(source.toPath()) && first == tip) return null
        val result = loadBatch(first, requireNotNull(pages[first]).parent)
        if (next - first >= result.size) return null
        if (layout != null && (result.size != layout.batchSize || sheetSize(first) != layout.cells)) return null
        for (n in first..tip) {
            val page = requireNotNull(pages[n])
            require(n == first || page.parent == n - 1)
            require(result[n - first].scene == page.scene)
        }
        return Script(first, result, privateScript(first))
    }

    private fun privateScript(first: Int) =
        file(first, "directed").isFile || file(first, "private").isFile

    private fun loadBatch(first: Int, parent: Int): List<StoryPage> {
        val packed = file(first, "plan-set").read(43 + 64 * 1024)
        val body = packed.copyOfRange(43, packed.size)
        val result = StoryPage.decodeBatch(body)
        val binding = tag(first, parent, result.first().scene)
        require(packed.decodeToString(0, 43) == digest("batch|$storyId|$binding", body))
        return result
    }

    // The batch or shared link is fsynced before the individual scene. Repair
    // either interruption from the verified text without sending another POST.
    private fun recoverScript(n: Int, parent: Int) {
        val plan = file(n, "bill-plan")
        if (!plan.isFile) return
        val owner = planOwner(n)
        val page = if (owner == n) {
            if (!file(n, "plan-set").isFile) return
            loadBatch(n, parent).first()
        } else {
            val script = requireNotNull(continuation(parent, n))
            check(script.first == owner)
            script.pages[n - owner]
        }
        val scene = file(n, "scene")
        if (scene.isFile) {
            require(scene.read(256).decodeToString() == page.scene)
        } else {
            saveStory(n, parent, page)
            scene.writeSafely(page.scene.toByteArray())
            storage.syncDirectory()
        }
        val charge = file(n, "bill-retry").takeIf { it.isFile } ?: plan
        if (charge.read(64).decodeToString() == "pending") {
            charge.writeSafely(receipt(null))
            storage.syncDirectory()
        }
    }

    private fun share(n: Int, from: Int, script: Script): StoryPage {
        require(from == n - 1 && n - script.first in 1 until MAX_PLAN)
        val page = script.pages[n - script.first]
        val journal = file(n, "bill-plan")
        check(Files.notExists(journal.toPath()))
        journal.writeSafely("shared ${script.first}".toByteArray())
        storage.syncDirectory()
        saveStory(n, from, page)
        file(n, "scene").writeSafely(page.scene.toByteArray())
        storage.syncDirectory()
        return page
    }

    private fun newBatch(n: Int, from: Int, previous: List<StoryPage>, number: Int,
                         key: () -> String, active: () -> Boolean, idea: String?, background: Boolean): Script {
        val hero = previous.lastOrNull()?.let { character(it.scene) } ?: openingHero
        val prior = if (n == 0) priorOpenings() else emptyList()
        val hidden = idea != null || (from >= 0 && (privateScript(from) ||
            (file(from, "bill-plan").isFile && privateScript(planOwner(from)))))
        if (hidden) {
            file(n, "private").writeSafely(byteArrayOf(1))
            storage.syncDirectory()
        }
        for (stage in listOf("plan", "retry")) {
            if (file(n, "bill-$stage").exists()) continue
            if (stage == "retry") {
                check(InferenceLog.pricedRejection(dir, n, file(n, "bill-plan").read(64).decodeToString()))
            }
            try {
                var script: Script? = null
                paid(n, stage, active, hidden, batch = background) { log ->
                    val plan = writer.planBatch(key(), hero, previous, number, prior, idea, log,
                        stage == "retry", layout?.batchSize ?: StoryPage.BATCH_SIZE)
                    log.checking("archive")
                    val first = plan.pages.first()
                    val body = plan.pages.joinToString(",", "{\"pages\":[", "]}") { it.encode().decodeToString() }.toByteArray()
                    require(body.size <= 64 * 1024)
                    val proof = digest("batch|$storyId|${tag(n, from, first.scene)}", body)
                    file(n, "plan-set").writeSafely(proof.toByteArray() + body)
                    saveStory(n, from, first)
                    file(n, "scene").writeSafely(first.scene.toByteArray())
                    script = Script(n, plan.pages, hidden)
                    plan.micros
                }
                return checkNotNull(script)
            } catch (bad: UnusableScene) {
                if (bad.micros == null) throw bad
            }
        }
        error("No usable page plan")
    }

    private fun planDraft(n: Int, parent: Int, key: () -> String, active: () -> Boolean,
                          previous: List<StoryPage>, number: Int): StoryPage {
        for (stage in listOf("plan", "retry")) {
            try {
                var page: StoryPage? = null
                paid(n, stage, active, false, batch = true) { log ->
                    val plan = writer.planPage(key(), previous, log, retry = stage == "retry", pageNumber = number)
                    val result = requireNotNull(plan.page)
                    saveStory(n, parent, result)
                    file(n, "scene").writeSafely(result.scene.toByteArray())
                    page = result
                    plan.micros
                }
                return requireNotNull(page)
            } catch (_: UnusableScene) {
                // Only an explicitly unusable, settled answer permits one more attempt.
            }
        }
        error("No usable continuation")
    }

    /** Worker only. No chaining from a draft. A second enqueue can never buy the same page. */
    @Synchronized fun prepareNext(parent: Int, key: () -> String, ready: () -> Boolean,
                                  progress: (String) -> Unit) {
        val n = count
        if (n == 0 || parent != n - 1 || pages[parent]?.draft != false ||
            draftParent(n) != null || !ready()) return
        reserveDraft(n, parent)
        advanceFrom(n, parent, key, ready, progress)
    }

    /** Resolve a real tap on the same serial worker as preparation. Read the index
     * here, since a draw in flight at tap time may just have committed. */
    @Synchronized fun turnFrom(parent: Int, key: () -> String, ready: () -> Boolean,
                               progress: (String) -> Unit): Int =
        turn(parent, null, key, ready, progress)

    /** Only locally approved story words. Never reuse a speculative plan for an explicit idea. */
    @Synchronized fun voiceTurnFrom(from: Int, suggestion: String, key: () -> String, ready: () -> Boolean,
                                    progress: (String) -> Unit): Int {
        require(primer.StoryWords.suggestion(suggestion) == suggestion)
        return turn(from, suggestion, key, ready, progress)
    }

    private fun turn(parent: Int, suggestion: String?, key: () -> String, ready: () -> Boolean,
                     progress: (String) -> Unit): Int {
        require(isVisible(parent))
        check(ready())
        seen(parent)
        check(filling == null)
        if (suggestion == null) offerCached(parent, ready)?.let { progress("cached"); return it }
        check(ready())
        val unfinished = draftParent(count)
        if (unfinished != null && (suggestion != null || unfinished != parent ||
                !Files.notExists(file(count, "directed").toPath()) || (planned && exhausted(count)))) {
            // A branch away from an interrupted draft must not inherit its text,
            // reference picture, in-flight audio or uncertain payment.
            check(!file(count, "commit").exists() && !file(count, "review").exists())
            val abandoned = maxOf(1, sheetSize(count))
            file(count, "abandoned").writeSafely(byteArrayOf(1))
            storage.syncDirectory()
            index = Index(pages + List(abandoned) { null })
        }
        val n = count
        if (suggestion != null || (draftParent(n) == null && listOf("bill-plan", "scene", "parent", "bill-draw")
                .none { file(n, it).exists() })) reserveDraft(n, parent, directed = suggestion != null)
        generate(n, parent, key, ready, progress, suggestion)
        if (pages[n]?.draft == true) index = Index(pages, n)
        return n
    }

    /** A focus interruption during the swirl must leave a reusable, paid draft. */
    @Synchronized fun seen(n: Int) {
        if (index.offered != n || n < 0) return
        val page = requireNotNull(pages[n])
        check(page.draft && draftParent(n) == page.parent)
        Files.delete(file(n, "ahead").toPath())
        storage.syncDirectory()
        index = Index(pages.toMutableList().apply { set(n, page.copy(draft = false)) })
    }

    /** Worker only. One illustration request per call, no generation from read, wake or restart. */
    fun advance(n: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) =
        advanceFrom(n, n - 1, key, ready, progress)

    @Synchronized fun advanceFrom(n: Int, parent: Int, key: () -> String, ready: () -> Boolean, progress: (String) -> Unit) =
        generate(n, parent, key, ready, progress, null)

    private fun generate(n: Int, parent: Int, key: () -> String, ready: () -> Boolean,
                         progress: (String) -> Unit, suggestion: String?, job: Refill? = null) {
        check(n == count && ready())
        check(suggestion != null || Files.notExists(file(n, "directed").toPath()))
        require(if (n == 0) parent == -1 else isVisible(parent) ||
            (job != null && job === filling && pages.getOrNull(parent) != null))
        draftParent(n)?.let { require(it == parent) }
        val sceneFile = file(n, "scene")
        val raw = file(n, "raw")
        val target = file(n, "page")
        check(listOf("commit", "review", "bill-inspect").all { Files.notExists(file(n, it).toPath()) })
        // A discarded caption has no usable scene or drawing to reuse on a different branch.
        val planBill = file(n, "bill-plan")
        val retryBill = file(n, "bill-retry")
        val drawBill = file(n, "bill-draw")
        if (planned && planBill.isFile) {
            check(parentOf(n) == parent)
            recoverScript(n, parent)
        }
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
        if (!planned) resolvePlan(n)
        check(!ledger().pending)
        val needsDraw = !raw.exists() && !target.exists()
        val needsPlan = !sceneFile.exists()
        if (needsDraw || needsPlan) check(dir.usableSpace > 64L * 1024 * 1024)
        val reference = if (needsDraw && n > 0) readPage(parent) else null
        if (!started && parentOf(n) != parent) {
            val marker = file(n, "parent")
            if (parent == n - 1) Files.delete(marker.toPath())
            else marker.writeSafely(parent.toString().toByteArray())
            storage.syncDirectory()
        }
        if (planned && !sceneFile.exists()) {
            val remaining = if (suggestion == null && !started && !discarded)
                continuation(parent, n) else null
            if (remaining != null) share(n, parent, remaining)
            else {
                progress("writing")
                val write = {
                    newBatch(n, parent, history(parent).map(::ancestor),
                        if (parent < 0) 1 else index.depths[parent] + 2, key, ready, suggestion, background = false)
                }
                if (job != null) job.calls.scope(write) else write()
            }
        } else if (!sceneFile.exists()) {
            val previous = if (n == 0) priorOpenings() else emptyList()
            // The two independent journal slots cap paid text calls across process death.
            for (part in listOf("plan", "retry")) {
                if (file(n, "bill-$part").exists()) continue
                progress(if (part == "plan") "writing" else "retrying")
                try {
                    paid(n, part, ready, directed = suggestion != null) { log ->
                        val slots = history(parent)
                        val plan = if (n == 0) {
                            writer.opening(key(), openingHero, previous, log, retry = part == "retry")
                        } else if (speech == null) {
                            writer.plan(key(), slots.map { requireNotNull(pages[it]).scene }, log,
                                retry = part == "retry", suggestion = suggestion)
                        } else {
                            writer.planPage(key(), slots.map(::ancestor), log, retry = part == "retry",
                                pageNumber = index.depths[parent] + 2, suggestion = suggestion)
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
                check(n > 0 && suggestion == null) // No invented fallback for an opening or voice request.
                sceneFile.writeSafely(fallback().toByteArray())
                storage.syncDirectory()
            }
        }
        val scene = sceneFile.read(256).decodeToString()
        require(NextScene.isGenerated(scene) && (n != 0 || validOpening(scene)))
        if (layout != null && planBill.isFile) {
            val owner = planOwner(n)
            if (file(owner, "plan-set").isFile) {
                val script = loadBatch(owner, parentOf(owner))
                if (script.size == layout.batchSize) {
                    val offset = n - owner
                    require(offset % layout.cells == 0 && script[offset].scene == scene)
                    val panels = script.subList(offset, offset + layout.cells)
                    return generateSheet(n, parent, owner, panels, layout, key, ready, progress, job, reference)
                }
            }
        }
        if (needsDraw) {
            progress("drawing")
            val privateText = suggestion != null || (planned && file(n, "bill-plan").isFile &&
                privateScript(planOwner(n)))
            paid(n, "draw", ready, directed = privateText) { log ->
                // Launch speech once beside the paid image. Neither a speech failure
                // nor waiting for its bytes can delay publication of this picture.
                speech?.let { narrator ->
                    try {
                        story(n, parent, scene)?.let {
                            narrator.start(n, it.speech(), key, ready, directed = privateText)
                        }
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
        val setEnd = if (planned && planBill.isFile) {
            val owner = planOwner(n)
            val script = loadBatch(owner, if (owner == n) parent else requireNotNull(pages[owner]).parent)
            n - owner == script.lastIndex
        } else true
        val published = pages + commitPicture(n, parent, scene, setEnd, progress)
        index = Index(if (n == 0 && file(1, "batch").isFile) published + listOf(null) else published)
    }

    private fun sheetSize(first: Int): Int {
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

    // The owner slot is committed last. A crash during splitting can replay the
    // paid raw sheet locally without issuing any new image or speech requests.
    private fun generateSheet(first: Int, parent: Int, owner: Int, panels: List<StoryPage>,
                              grid: SheetLayout, key: () -> String, ready: () -> Boolean,
                              progress: (String) -> Unit, job: Refill?, reference: ByteArray?) {
        val raw = file(first, "raw")
        val charge = file(first, "bill-draw")
        val hidden = privateScript(owner)
        val size = sheetSize(first)
        if (size == 0) {
            check(!raw.exists() && !charge.exists())
            for (n in first + 1 until first + grid.cells) {
                check(!file(n, "commit").exists() && !file(n, "bill-draw").exists() &&
                    !file(n, "bill-speak").exists() && !file(n, "bill-plan").exists())
            }
            file(first, "sheet").writeSafely(grid.cells.toString().toByteArray())
        } else check(size == grid.cells)
        for (i in 1 until grid.cells) {
            val n = first + i
            fun bind(part: String, value: String) {
                val marker = file(n, part)
                if (marker.exists()) check(marker.read(256).decodeToString() == value)
                else marker.writeSafely(value.toByteArray())
            }
            bind("ahead", (n - 1).toString())
            bind("bill-plan", "shared $owner")
            bind("scene", panels[i].scene)
            saveStory(n, n - 1, panels[i])
        }
        storage.syncDirectory()
        if (!raw.exists()) {
            progress("drawing")
            // A page turn changes the foreground request token. Queued clips
            // stay valid for the same branch and reader session across turns.
            val branch = speechVisit
            val session = speechSession?.invoke() ?: ready
            val canSpeak = { branch === speechVisit && job?.calls?.cancelled != true && session() }
            paid(first, "draw", ready, hidden, reference = parent) { log ->
                for ((i, plan) in panels.withIndex()) {
                    try {
                        speech?.start(first + i, plan.speech(), key, canSpeak, directed = hidden, background = job?.calls)
                    } catch (_: Exception) {
                        // A missing clip pauses autoplay, but the image remains available.
                    }
                }
                val draw = { router.drawSheet(key(), panels.map { it.scene }, grid, reference, log) }
                val result = if (job == null) draw() else job.calls.scope(draw)
                log.checking("archive")
                raw.writeSafely(result.image)
                log.image(result.image)
                result.cost?.toBigDecimal()?.toMicros()
            }
        }
        check(charge.read(64).decodeToString().let { it == "unknown" || it.matches(Regex("done [0-9]{1,54}")) })
        progress("normalize")
        val cells = split(raw.read(8 * 1024 * 1024), grid)
        require(cells.size == grid.cells)
        cells.forEach(::validate)
        val committed = cells.indices.reversed().map { i ->
            if (i > 0) {
                val bill = file(first + i, "bill-draw")
                val shared = "shared $first"
                if (bill.exists()) check(bill.read(64).decodeToString() == shared)
                else bill.writeSafely(shared.toByteArray())
            }
            publishJpeg(first + i, if (i == 0) parent else first + i - 1, panels[i].scene, cells[i],
                first + i - owner == grid.batchSize - 1, progress)
        }.asReversed()
        synchronized(this) {
            check(count == first)
            index = Index(pages + committed, index.offered)
            job?.notifyReaders()
        }
    }

    private fun commitPicture(n: Int, parent: Int, scene: String, setEnd: Boolean, progress: (String) -> Unit): Page {
        val raw = file(n, "raw")
        progress("normalize")
        // Only reuse raw bytes with a settled receipt. An uncommitted JPEG can be incomplete.
        val jpeg = convert(raw.read(8 * 1024 * 1024))
        return publishJpeg(n, parent, scene, jpeg, setEnd, progress)
    }

    private fun publishJpeg(n: Int, parent: Int, scene: String, jpeg: ByteArray,
                            setEnd: Boolean, progress: (String) -> Unit): Page {
        validate(jpeg)
        file(n, "page").writeSafely(jpeg)
        progress("publish")
        val tag = tag(n, parent, scene)
        val proof = digest(tag, jpeg)
        storage.syncDirectory()
        file(n, "commit").writeSafely(proof.toByteArray())
        storage.syncDirectory()
        return Page(scene, proof, tag, parent, file(n, "ahead").isFile, setEnd)
    }
}
