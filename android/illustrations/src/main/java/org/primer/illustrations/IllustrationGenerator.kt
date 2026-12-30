package org.primer.illustrations

/** Produces committed cells. Publication into the live index stays on MapleBook's monitor. */
internal class IllustrationGenerator(
    private val archive: StoryArchive,
    private val ledger: GenerationLedger,
    private val narration: StoryNarration,
    private val router: Router,
    private val convert: (ByteArray) -> ByteArray,
    private val split: (ByteArray, SheetLayout) -> List<ByteArray>,
    private val planned: Boolean,
    private val layout: SheetLayout?
) {
    fun draft(n: Int, from: Int, anchor: Int, plan: StoryPage, setEnd: Boolean,
              key: () -> String, active: () -> Boolean, hideText: Boolean, calls: RefillCalls): ArchivePage {
        val ref = archive.readPage(anchor)
        ledger.paid(n, "draw", active, hideText, batch = true, reference = anchor) { log ->
            val receipt = calls.scope { router.draw(key(), plan.scene, null, ref, log) }
            log.checking("archive")
            archive.file(n, "raw").writeSafely(receipt.image)
            log.image(receipt.image)
            receipt.cost?.toBigDecimal()?.toMicros()
        }
        return commitPicture(n, from, plan.scene, setEnd) {}
    }

    fun draw(n: Int, parent: Int, drawing: StoryPlanner.Drawing, key: () -> String,
             ready: () -> Boolean, progress: (String) -> Unit, directed: Boolean, calls: RefillCalls?): List<ArchivePage> {
        val (scene, needsDraw, reference) = drawing
        val planBill = archive.file(n, "bill-plan")
        if (layout != null && planBill.isFile) {
            val owner = archive.planOwner(n)
            if (archive.file(owner, "plan-set").isFile) {
                val script = archive.loadBatch(owner, archive.parentOf(owner))
                if (script.size == layout.batchSize) {
                    val offset = n - owner
                    require(offset % layout.cells == 0 && script[offset].scene == scene)
                    val panels = script.subList(offset, offset + layout.cells)
                    return generateSheet(n, parent, owner, panels, layout, key, ready, progress, calls, reference)
                }
            }
        }
        if (needsDraw) {
            progress("drawing")
            val privateText = directed || (planned && archive.file(n, "bill-plan").isFile &&
                archive.privateScript(archive.planOwner(n)))
            ledger.paid(n, "draw", ready, directed = privateText) { log ->
                // Launch speech once beside the paid image. Neither a speech failure
                // nor waiting for its bytes can delay publication of this picture.
                narration.start(n, key, ready, privateText) { archive.story(n, parent, scene) }
                val receipt = router.draw(key(), scene, null, reference, log)
                log.checking("archive")
                archive.file(n, "raw").writeSafely(receipt.image)
                log.image(receipt.image)
                log.checking("usage")
                receipt.cost?.toBigDecimal()?.toMicros()
            }
        }
        check(archive.file(n, "bill-draw").isFile && (n == 0 || archive.file(n, "bill-plan").isFile))
        val setEnd = if (planned && planBill.isFile) {
            val owner = archive.planOwner(n)
            val script = archive.loadBatch(owner, if (owner == n) parent else requireNotNull(archive.pages[owner]).parent)
            n - owner == script.lastIndex
        } else true
        return listOf(commitPicture(n, parent, scene, setEnd, progress))
    }

    // The owner slot is committed last. A crash during splitting can replay the
    // paid raw sheet locally without issuing any new image or speech requests.
    private fun generateSheet(first: Int, parent: Int, owner: Int, panels: List<StoryPage>,
                              grid: SheetLayout, key: () -> String, ready: () -> Boolean,
                              progress: (String) -> Unit, calls: RefillCalls?, reference: ByteArray?): List<ArchivePage> {
        val raw = archive.file(first, "raw")
        val charge = archive.file(first, "bill-draw")
        val hidden = archive.privateScript(owner)
        val size = archive.sheetSize(first)
        if (size == 0) {
            check(!raw.exists() && !charge.exists())
            for (n in first + 1 until first + grid.cells) {
                check(!archive.file(n, "commit").exists() && !archive.file(n, "bill-draw").exists() &&
                    !archive.file(n, "bill-speak").exists() && !archive.file(n, "bill-plan").exists())
            }
            archive.file(first, "sheet").writeSafely(grid.cells.toString().toByteArray())
        } else check(size == grid.cells)
        for (i in 1 until grid.cells) {
            val n = first + i
            fun bind(part: String, value: String) {
                val marker = archive.file(n, part)
                if (marker.exists()) check(marker.read(256).decodeToString() == value)
                else marker.writeSafely(value.toByteArray())
            }
            bind("ahead", (n - 1).toString())
            bind("bill-plan", "shared $owner")
            bind("scene", panels[i].scene)
            archive.saveStory(n, n - 1, panels[i])
        }
        archive.sync()
        if (!raw.exists()) {
            progress("drawing")
            val canSpeak = narration.sheetReady(ready, calls)
            ledger.paid(first, "draw", ready, hidden, reference = parent) { log ->
                for ((i, plan) in panels.withIndex()) {
                    narration.start(first + i, key, canSpeak, hidden, calls) { plan }
                }
                val draw = { router.drawSheet(key(), panels.map { it.scene }, grid, reference, log) }
                val result = if (calls == null) draw() else calls.scope(draw)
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
        return cells.indices.reversed().map { i ->
            if (i > 0) {
                val bill = archive.file(first + i, "bill-draw")
                val shared = "shared $first"
                if (bill.exists()) check(bill.read(64).decodeToString() == shared)
                else bill.writeSafely(shared.toByteArray())
            }
            archive.publishJpeg(first + i, if (i == 0) parent else first + i - 1, panels[i].scene, cells[i],
                first + i - owner == grid.batchSize - 1, progress)
        }.asReversed()
    }

    private fun commitPicture(n: Int, parent: Int, scene: String, setEnd: Boolean, progress: (String) -> Unit): ArchivePage {
        val raw = archive.file(n, "raw")
        progress("normalize")
        // Only reuse raw bytes with a settled receipt. An uncommitted JPEG can be incomplete.
        val jpeg = convert(raw.read(8 * 1024 * 1024))
        return archive.publishJpeg(n, parent, scene, jpeg, setEnd, progress)
    }
}
