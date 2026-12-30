package org.primer.illustrations

import java.math.BigInteger
import java.nio.file.Files
import org.primer.illustrations.MapleBook.Companion.MAX_PLAN

/** Non-speech receipts. Only the scan holds ledgerLock, never a provider call. */
internal class GenerationLedger(
    private val archive: StoryArchive,
    private val refillStart: () -> Int?
) {
    // Only two priced, explicitly rejected responses exhaust a journal.
    // A saved batch can still repair a missing scene after an interrupted write.
    fun exhausted(n: Int): Boolean {
        if (!archive.file(n, "bill-retry").isFile || !Files.notExists(archive.file(n, "scene").toPath()) ||
            !Files.notExists(archive.file(n, "plan-set").toPath())) return false
        check(listOf("story", "raw", "page", "voice.mp3", "commit", "review", "bill-draw", "bill-speak", "bill-inspect")
            .all { Files.notExists(archive.file(n, it).toPath()) })
        val rows = InferenceLog.rows(archive.dir, n..n)
        check(rows.size == 2)
        for ((i, part) in listOf("plan", "retry").withIndex()) {
            val row = rows[i].toByteArray().json()
            check(row["page"].asInt == n + 1 && row["stage"].asString == part)
            val outcome = row["outcome"].asString
            val reason = row["finishReason"].asString
            check((reason == "stop" && outcome in setOf("failed-page", "failed-repeat", "failed-message")) ||
                (reason == "length" && outcome == "failed-finish"))
            val amount = archive.file(n, "bill-$part").read(64).decodeToString()
            check(amount.matches(Regex("done [0-9]{1,54}")) &&
                amount == "done ${row["accountedMicrosUsd"].asString}")
        }
        return true
    }

    private val stages = listOf("plan", "retry", "draw", "inspect")
    fun receipt(cost: BigInteger?) = (if (cost == null) "unknown" else "done $cost").toByteArray()

    // Rebuild once per process, then only scan the open slot. Completed slots are immutable.
    private val ledgerLock = Any()
    private var closed = 0
    data class Charges(val micros: BigInteger, val unknown: Int, val pending: Boolean)
    private var settled = Charges(BigInteger.ZERO, 0, false)
    fun charges(): Charges = synchronized(ledgerLock) {
        // The worker publishes the active job before increasing the slot count.
        // Read the count first so a concurrent reservation cannot look abandoned.
        val end = archive.count
        val open = refillStart()
        var spend = settled.micros
        var unknown = settled.unknown
        var pending = false
        for (n in closed..end) {
            // Earlier resets stored local opening art without raw provider bytes or a bill.
            val abandoned = n < end && archive.pages[n] == null && (open == null || n < open)
            if (n < end && archive.pages[n] != null && (n > 0 || archive.storyId == 0 || archive.file(n, "raw").exists())) {
                require(archive.file(n, "bill-draw").isFile && (n == 0 || archive.file(n, "bill-plan").isFile))
                if (archive.file(n, "review").exists()) require(archive.file(n, "bill-inspect").isFile)
            }
            for (part in stages) {
                val charge = archive.file(n, "bill-$part")
                if (Files.notExists(charge.toPath())) continue
                val receipt = charge.read(64).decodeToString()
                when {
                    receipt.isEmpty() || receipt == "pending" -> if (abandoned) unknown++ else pending = true
                    receipt == "unknown" -> unknown++
                    part in setOf("draw", "plan") && receipt.startsWith("shared ") -> {
                        // Each writer and sheet is charged exactly once at its first cell.
                        val owner = receipt.substringAfter(' ').toInt()
                        check(owner >= 0 && n - owner in 1 until MAX_PLAN && archive.file(owner, "bill-$part").isFile)
                        if (part == "plan") check(archive.file(owner, "plan-set").isFile)
                        else check(n - owner < archive.sheetSize(owner))
                    }
                    receipt.matches(Regex("done [0-9]{1,54}")) ||
                        (part == "plan" && receipt == "lost 1500") -> {
                        // Preserve historical amounts already booked by older releases.
                        spend += receipt.substringAfter(' ').toBigInteger()
                    }
                    else -> error("Invalid receipt")
                }
            }
            if (n < end && !pending && (open == null || n < open)) {
                settled = Charges(spend, unknown, false)
                closed = n + 1
            }
        }
        Charges(spend, unknown, pending)
    }

    fun paid(n: Int, part: String, ready: () -> Boolean, directed: Boolean,
             batch: Boolean = false, reference: Int = archive.parentOf(n), call: (InferenceLog) -> BigInteger?) {
        if (batch) check(n in checkNotNull(refillStart()) until archive.count && archive.pages[n] == null)
        else check(n == archive.count && !charges().pending)
        check(ready())
        val charge = archive.file(n, "bill-$part")
        check(charge.createNewFile())
        charge.writeSafely("pending".toByteArray())
        archive.sync()
        val log = InferenceLog(archive.dir, n, part, reference, if (directed) ready else null)
        val cost = try {
            val amount = call(log)
            log.checking("receipt")
            require(amount == null || amount.signum() >= 0)
            archive.sync()
            charge.writeSafely(receipt(amount))
            archive.sync()
            amount
        } catch (e: VoiceCanceledBeforeSend) {
            log.finish(BigInteger.ZERO, e)
            charge.writeSafely(receipt(BigInteger.ZERO))
            archive.sync()
            throw e
        } catch (e: UnusableScene) {
            log.finish(e.micros, e)
            charge.writeSafely(receipt(e.micros))
            archive.sync()
            throw e
        } catch (e: Exception) {
            log.finish(null, e)
            throw e
        }
        log.finish(cost, null)
    }
}
