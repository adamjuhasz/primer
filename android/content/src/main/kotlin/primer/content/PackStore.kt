package primer.content

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import java.nio.file.StandardOpenOption.READ

private const val MAX_IDS = 1024
private const val MAX_STATE = 64 * 1024

private data class Slot(val number: Int, val hash: String)

private data class State(
    val active: Slot? = null,
    val previous: Slot? = null,
    val revisions: Map<String, Int> = emptyMap(),
)

internal enum class Step { COPYING, STAGED, VERIFIED, SLOT_READY, POINTER_READY, COMMITTED }

/** One instance owns an app-private directory. All operations require a worker thread. */
class PackStore(
    private val directory: File,
    keys: Map<String, ByteArray>,
    decode: (ByteArray) -> Boolean,
) {
    private val verifier = PackVerifier(keys, decode)
    private val pointer = File(directory, "state")
    private val pending = File(directory, "state.tmp")
    private val staging = File(directory, "pack.tmp")

    internal var checkpoint: (Step) -> Unit = {}
    internal var available: () -> Long = { directory.usableSpace }

    private fun slot(number: Int) = File(directory, "pack-$number")

    @Synchronized
    fun load(): Book? = try {
        val state = readState()
        readSlot(state.active) ?: readSlot(state.previous)
    } catch (_: IOException) {
        null
    }

    private fun readSlot(ref: Slot?): Book? = try {
        ref?.let { verifier.verify(slot(it.number)).takeIf { book -> book.manifestHash == it.hash } }
    } catch (_: IOException) {
        null
    }

    @Synchronized
    fun install(input: InputStream): Book {
        if (directory.mkdirs()) sync(directory.absoluteFile.parentFile)
        checkPack(Files.isDirectory(directory.toPath(), NOFOLLOW_LINKS))
        val state = readState()
        val next = (0..2).first { it != state.active?.number && it != state.previous?.number }
        Files.deleteIfExists(staging.toPath())
        Files.deleteIfExists(pending.toPath())
        Files.deleteIfExists(slot(next).toPath())
        try {
            stage(input)
            val book = verifier.verify(staging)
            checkPack(book.revision > (state.revisions[book.packId] ?: 0))
            val revisions = state.revisions + (book.packId to book.revision)
            checkPack(revisions.size <= MAX_IDS)
            val current = if (readSlot(state.active) != null) state.active else state.previous
            if (state.active == null) commit(state)
            checkpoint(Step.VERIFIED)
            move(staging, slot(next))
            checkpoint(Step.SLOT_READY)
            val installed = book.at(slot(next))
            commit(State(Slot(next, book.manifestHash), current, revisions))
            return installed
        } finally {
            Files.deleteIfExists(staging.toPath())
        }
    }

    /** Caller must independently authorize rollback. The high-water marks survive it. */
    @Synchronized
    fun rollback(): Book {
        val state = readState()
        val previous = readSlot(state.previous) ?: throw IOException("No verified previous book")
        commit(state.copy(active = state.previous, previous = state.active))
        return previous
    }

    private fun stage(input: InputStream) {
        val buffer = ByteArray(32 * 1024)
        var total = 0
        FileOutputStream(staging).use { output ->
            while (true) {
                // One extra byte distinguishes a full archive from an oversized stream.
                val limit = minOf(buffer.size, ARCHIVE_LIMIT - total + 1)
                val count = input.read(buffer, 0, limit)
                if (count == -1) break
                checkPack(count in 1..limit && total <= ARCHIVE_LIMIT - count)
                checkPack(available() >= count + MAX_STATE)
                output.write(buffer, 0, count)
                total += count
                checkpoint(Step.COPYING)
            }
            output.fd.sync()
        }
        checkpoint(Step.STAGED)
    }

    private fun readState(): State {
        if (Files.notExists(pointer.toPath(), NOFOLLOW_LINKS)) {
            checkPack((0..2).none { Files.exists(slot(it).toPath(), NOFOLLOW_LINKS) })
            return State()
        }
        checkPack(Files.isRegularFile(pointer.toPath(), NOFOLLOW_LINKS))
        val length = pointer.length()
        checkPack(length in 33..MAX_STATE.toLong())
        val bytes = ByteArray(length.toInt())
        java.io.DataInputStream(pointer.inputStream()).use { it.readFully(bytes) }
        val data = bytes.copyOf(bytes.size - 32)
        checkPack(sha256(data).contentEquals(bytes.copyOfRange(data.size, bytes.size)))
        val lines = String(data, Charsets.US_ASCII).split('\n')
        if (lines == listOf("-1", "-1")) return State()
        checkPack(lines.size in 3..MAX_IDS + 2)
        val active = parseSlot(lines[0]) ?: throw IOException("Missing active slot")
        val previous = parseSlot(lines[1])
        checkPack(active.number != previous?.number)
        val revisions = mutableMapOf<String, Int>()
        for (line in lines.drop(2)) {
            val id = line.substringBefore('=')
            val revision = line.substringAfter('=').toIntOrNull() ?: throw IOException("Invalid revision")
            checkPack(packIdPattern.matches(id) && revision > 0 && revisions.put(id, revision) == null)
        }
        return State(active, previous, revisions)
    }

    private fun parseSlot(line: String): Slot? {
        if (line == "-1") return null
        checkPack(line.matches(Regex("[0-2]=[a-f0-9]{64}")))
        return Slot(line[0].digitToInt(), line.substring(2))
    }

    private fun commit(state: State) {
        fun encode(ref: Slot?) = if (ref == null) "-1" else "${ref.number}=${ref.hash}"
        val bytes = buildString {
            append(encode(state.active)).append('\n').append(encode(state.previous))
            for ((id, revision) in state.revisions) append('\n').append(id).append('=').append(revision)
        }.toByteArray(Charsets.US_ASCII)
        Files.deleteIfExists(pending.toPath())
        FileOutputStream(pending).use {
            it.write(bytes)
            it.write(sha256(bytes))
            it.fd.sync()
        }
        if (state.active != null) checkpoint(Step.POINTER_READY)
        move(pending, pointer)
        if (state.active != null) checkpoint(Step.COMMITTED)
    }

    private fun move(from: File, to: File) {
        Files.move(from.toPath(), to.toPath(), ATOMIC_MOVE, REPLACE_EXISTING)
        sync(directory)
    }

    private fun sync(dir: File) {
        FileChannel.open(dir.toPath(), READ).use { it.force(true) }
    }
}
