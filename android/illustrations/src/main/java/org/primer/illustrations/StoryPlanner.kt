package org.primer.illustrations

import java.io.File
import java.nio.file.Files
import org.primer.illustrations.MapleBook.Companion.MAX_PLAN

/** Plans new pages and repairs interrupted scripts before any image can be purchased. */
internal class StoryPlanner(
    private val archive: StoryArchive,
    private val ledger: GenerationLedger,
    private val writer: NextScene,
    private val planned: Boolean,
    private val narrated: Boolean,
    private val layout: SheetLayout?
) {
    private fun priorOpenings() = buildList {
        add(SEED)
        add(MOSS_SEED)
        for (id in maxOf(0, archive.storyId - 12) until archive.storyId) {
            val file = File(archive.dir.parentFile, storyFolder(id)).resolve("0-scene")
            runCatching { file.read(256).decodeToString() }.getOrNull()?.let { add(it) }
        }
    }

    private fun fallback() = "${character(requireNotNull(archive.pages[0]).scene)} discovers something unexpected that changes the adventure"

    // A lost text call may have been charged. On the next explicit tap let Klein improvise
    // from the last image instead of replaying the request or resetting the story.
    private fun resolvePlan(n: Int) {
        val retry = archive.file(n, "bill-retry")
        val bill = if (retry.exists()) retry else archive.file(n, "bill-plan")
        if (n == 0 || !bill.isFile || bill.read(64).decodeToString() != "pending") return
        check(!archive.file(n,"bill-draw").exists() && !archive.file(n,"bill-inspect").exists())
        val planned = archive.file(n, "scene")
        if (!planned.exists()) {
            val next = fallback()
            planned.writeSafely(next.toByteArray())
            archive.sync()
        }
        bill.writeSafely("unknown".toByteArray())
        archive.sync()
    }

    // An old single-page archive has no plan-set. A branch, cancelled slot or
    // lost drawing must never supply story notes to a different continuation.
    fun continuation(tip: Int, next: Int): StoryScript? {
        if (tip < 0 || tip != next - 1 || !archive.file(tip, "bill-plan").isFile) return null
        val first = archive.planOwner(tip)
        if (next - first >= MAX_PLAN) return null
        val source = archive.file(first, "plan-set")
        if (Files.notExists(source.toPath()) && first == tip) return null
        val result = archive.loadBatch(first, requireNotNull(archive.pages[first]).parent)
        if (next - first >= result.size) return null
        if (layout != null && (result.size != layout.batchSize || archive.sheetSize(first) != layout.cells)) return null
        for (n in first..tip) {
            val page = requireNotNull(archive.pages[n])
            require(n == first || page.parent == n - 1)
            require(result[n - first].scene == page.scene)
        }
        return StoryScript(first, result, archive.privateScript(first))
    }

    // The batch or shared link is fsynced before the individual scene. Repair
    // either interruption from the verified text without sending another POST.
    private fun recoverScript(n: Int, parent: Int) {
        val plan = archive.file(n, "bill-plan")
        if (!plan.isFile) return
        val owner = archive.planOwner(n)
        val page = if (owner == n) {
            if (!archive.file(n, "plan-set").isFile) return
            archive.loadBatch(n, parent).first()
        } else {
            val script = requireNotNull(continuation(parent, n))
            check(script.first == owner)
            script.pages[n - owner]
        }
        val scene = archive.file(n, "scene")
        if (scene.isFile) {
            require(scene.read(256).decodeToString() == page.scene)
        } else {
            archive.saveStory(n, parent, page)
            scene.writeSafely(page.scene.toByteArray())
            archive.sync()
        }
        val charge = archive.file(n, "bill-retry").takeIf { it.isFile } ?: plan
        if (charge.read(64).decodeToString() == "pending") {
            charge.writeSafely(ledger.receipt(null))
            archive.sync()
        }
    }

    fun share(n: Int, from: Int, script: StoryScript): StoryPage {
        require(from == n - 1 && n - script.first in 1 until MAX_PLAN)
        val page = script.pages[n - script.first]
        val journal = archive.file(n, "bill-plan")
        check(Files.notExists(journal.toPath()))
        journal.writeSafely("shared ${script.first}".toByteArray())
        archive.sync()
        archive.saveStory(n, from, page)
        archive.file(n, "scene").writeSafely(page.scene.toByteArray())
        archive.sync()
        return page
    }

    fun newBatch(n: Int, from: Int, previous: List<StoryPage>, number: Int,
                         key: () -> String, active: () -> Boolean, idea: String?, background: Boolean): StoryScript {
        val hero = previous.lastOrNull()?.let { character(it.scene) } ?: archive.openingHero
        val prior = if (n == 0) priorOpenings() else emptyList()
        val hidden = idea != null || (from >= 0 && (archive.privateScript(from) ||
            (archive.file(from, "bill-plan").isFile && archive.privateScript(archive.planOwner(from)))))
        if (hidden) {
            archive.file(n, "private").writeSafely(byteArrayOf(1))
            archive.sync()
        }
        for (stage in listOf("plan", "retry")) {
            if (archive.file(n, "bill-$stage").exists()) continue
            if (stage == "retry") {
                check(InferenceLog.pricedRejection(archive.dir, n, archive.file(n, "bill-plan").read(64).decodeToString()))
            }
            try {
                var script: StoryScript? = null
                ledger.paid(n, stage, active, hidden, batch = background) { log ->
                    val plan = writer.planBatch(key(), hero, previous, number, prior, idea, log,
                        stage == "retry", layout?.batchSize ?: StoryPage.BATCH_SIZE)
                    log.checking("archive")
                    val first = plan.pages.first()
                    val body = plan.pages.joinToString(",", "{\"pages\":[", "]}") { it.encode().decodeToString() }.toByteArray()
                    require(body.size <= 64 * 1024)
                    val proof = archive.digest("batch|${archive.storyId}|${archive.tag(n, from, first.scene)}", body)
                    archive.file(n, "plan-set").writeSafely(proof.toByteArray() + body)
                    archive.saveStory(n, from, first)
                    archive.file(n, "scene").writeSafely(first.scene.toByteArray())
                    script = StoryScript(n, plan.pages, hidden)
                    plan.micros
                }
                return checkNotNull(script)
            } catch (bad: UnusableScene) {
                if (bad.micros == null) throw bad
            }
        }
        error("No usable page plan")
    }

    fun planDraft(n: Int, parent: Int, key: () -> String, active: () -> Boolean,
                          previous: List<StoryPage>, number: Int): StoryPage {
        for (stage in listOf("plan", "retry")) {
            try {
                var page: StoryPage? = null
                ledger.paid(n, stage, active, false, batch = true) { log ->
                    val plan = writer.planPage(key(), previous, log, retry = stage == "retry", pageNumber = number)
                    val result = requireNotNull(plan.page)
                    archive.saveStory(n, parent, result)
                    archive.file(n, "scene").writeSafely(result.scene.toByteArray())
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

    data class Drawing(val scene: String, val needsDraw: Boolean, val reference: ByteArray?)

    fun prepare(n: Int, parent: Int, key: () -> String, ready: () -> Boolean,
                progress: (String) -> Unit, suggestion: String?, calls: RefillCalls?): Drawing {
        val sceneFile = archive.file(n, "scene")
        val raw = archive.file(n, "raw")
        val target = archive.file(n, "page")
        check(listOf("commit", "review", "bill-inspect").all { Files.notExists(archive.file(n, it).toPath()) })
        // A discarded caption has no usable scene or drawing to reuse on a different branch.
        val planBill = archive.file(n, "bill-plan")
        val retryBill = archive.file(n, "bill-retry")
        val drawBill = archive.file(n, "bill-draw")
        if (planned && planBill.isFile) {
            check(archive.parentOf(n) == parent)
            recoverScript(n, parent)
        }
        val empty = !sceneFile.exists() && !raw.exists() && !target.exists() && !drawBill.exists()
        if (n > 0 && empty && planBill.isFile && !retryBill.exists() &&
            planBill.read(64).decodeToString() == "pending") {
            InferenceLog.rejectedPlan(archive.dir, n)?.let {
                planBill.writeSafely(ledger.receipt(it.micros))
                archive.sync()
            }
        }
        val discarded = empty && planBill.isFile && !retryBill.exists() &&
            planBill.read(64).decodeToString().let { it == "unknown" || it.startsWith("done ") }
        val started = !empty || retryBill.exists() || (planBill.exists() && !discarded)
        if (started) check(archive.parentOf(n) == parent)
        if (!planned) resolvePlan(n)
        check(!ledger.charges().pending)
        val needsDraw = !raw.exists() && !target.exists()
        val needsPlan = !sceneFile.exists()
        if (needsDraw || needsPlan) check(archive.dir.usableSpace > 64L * 1024 * 1024)
        val reference = if (needsDraw && n > 0) archive.readPage(parent) else null
        if (!started && archive.parentOf(n) != parent) {
            val marker = archive.file(n, "parent")
            if (parent == n - 1) Files.delete(marker.toPath())
            else marker.writeSafely(parent.toString().toByteArray())
            archive.sync()
        }
        if (planned && !sceneFile.exists()) {
            val remaining = if (suggestion == null && !started && !discarded)
                continuation(parent, n) else null
            if (remaining != null) share(n, parent, remaining)
            else {
                progress("writing")
                val write = {
                    newBatch(n, parent, archive.history(parent).map(archive::ancestor),
                        if (parent < 0) 1 else archive.index.depths[parent] + 2, key, ready, suggestion, background = false)
                }
                if (calls != null) calls.scope(write) else write()
            }
        } else if (!sceneFile.exists()) {
            val previous = if (n == 0) priorOpenings() else emptyList()
            // The two independent journal slots cap paid text calls across process death.
            for (part in listOf("plan", "retry")) {
                if (archive.file(n, "bill-$part").exists()) continue
                progress(if (part == "plan") "writing" else "retrying")
                try {
                    ledger.paid(n, part, ready, directed = suggestion != null) { log ->
                        val slots = archive.history(parent)
                        val plan = if (n == 0) {
                            writer.opening(key(), archive.openingHero, previous, log, retry = part == "retry")
                        } else if (!narrated) {
                            writer.plan(key(), slots.map { requireNotNull(archive.pages[it]).scene }, log,
                                retry = part == "retry", suggestion = suggestion)
                        } else {
                            writer.planPage(key(), slots.map(archive::ancestor), log, retry = part == "retry",
                                pageNumber = archive.index.depths[parent] + 2, suggestion = suggestion)
                        }
                        log.checking("archive")
                        plan.page?.let { archive.saveStory(n, parent, it) }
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
                archive.sync()
            }
        }
        val scene = sceneFile.read(256).decodeToString()
        require(NextScene.isGenerated(scene) && (n != 0 || archive.validOpening(scene)))
        return Drawing(scene, needsDraw, reference)
    }
}
