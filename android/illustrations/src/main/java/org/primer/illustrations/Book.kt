package org.primer.illustrations

import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.security.MessageDigest
import java.util.Base64

const val TITLE = "Pip and the Pocket Moon"
data class Spread(val verse: String, val scene: String) {
    val prompt get() = "Original cut-paper picture book, portrait 3:4, indigo sky, teal hills, coral flowers. " +
        "One small cream rabbit named Pip with long ears and a coral scarf, $scene. " +
        "Gentle, warm, uncluttered, centered composition. No lettering, logos or borders."
}

val story = listOf(
    Spread("At dusk, Pip found the moon in a puddle.", "looking down at a round golden reflection in a puddle"),
    Spread("“You’ll get wet!” Pip fetched a little cup.", "bringing a small blue teacup to the shining puddle"),
    Spread("Scoop! A pocket moon, just the right size.", "admiring a tiny golden moon reflected in a blue teacup"),
    Spread("One hop. Two hops. The moon slipped out.", "hopping with a blue teacup, water drops sparkling in the air"),
    Spread("Pip looked up. There it was, safe in the sky.", "looking up at a big golden full moon over the hills"),
    Spread("All the way home, the moon hopped along.", "going home to a cozy burrow under the golden moon"),
)

internal fun File.writeSafely(bytes: ByteArray) {
    val temp = File(parentFile, "$name.new")
    FileOutputStream(temp).use { it.write(bytes); it.fd.sync() }
    Files.move(temp.toPath(), toPath(), ATOMIC_MOVE)
}

private fun hash(index: Int, data: ByteArray): String {
    val digest = MessageDigest.getInstance("SHA-256")
    digest.update("$TITLE|$index|${story[index].verse}|${story[index].prompt}|".toByteArray())
    return Base64.getUrlEncoder().withoutPadding().encodeToString(digest.digest(data))
}

data class Page(val data: ByteArray, val id: String)
data class Receipt(val image: ByteArray, val cost: String?)

/** Serialized on the process-wide adult editor worker. Published pages survive rejection of new drafts. */
class Book(private val root: File) {
    private fun slot(index: Int, draft: Boolean): File {
        require(index in story.indices)
        return File(root, "${if (draft) "draft" else "page"}-$index")
    }

    fun read(index: Int, draft: Boolean = false): Page? {
        val file = slot(index, draft)
        if (!file.exists()) return null
        require(file.length() in 44L..(43L + MAX_PAGE))
        val bytes = file.readBytes()
        val data = bytes.copyOfRange(43, bytes.size)
        val id = hash(index, data)
        require(String(bytes, 0, 43, Charsets.US_ASCII) == id)
        return Page(data, id)
    }

    fun stage(index: Int, data: ByteArray) {
        require(data.size in 1..MAX_PAGE)
        slot(index, true).writeSafely(hash(index, data).toByteArray() + data)
    }

    fun approve(index: Int, reviewedId: String) {
        require(read(index, true)?.id == reviewedId)
        Files.move(slot(index, true).toPath(), slot(index, false).toPath(), ATOMIC_MOVE)
    }

    fun reject(index: Int) = Files.deleteIfExists(slot(index, true).toPath())

    fun ready() = story.indices.all { read(it) != null }

    private val ledger get() = File(root, "charges")
    fun entries(): List<String> {
        if (!ledger.exists()) return emptyList()
        require(ledger.length() in 1..16384)
        return ledger.readLines().also { lines ->
            require(lines.size <= 100 && lines.all { ENTRY.matches(it) })
        }
    }
    fun pending() = entries().lastOrNull()?.endsWith("pending") == true

    private fun record(lines: List<String>) = ledger.writeSafely(lines.joinToString("\n").toByteArray())

    fun reconcile() {
        check(pending())
        record(entries().dropLast(1) + entries().last().replace("pending", "checked"))
    }

    fun generate(index: Int, quote: Int, send: (String) -> Receipt) {
        require(quote in 1..MAX_MICROS)
        val prompt = story[index].prompt
        val history = entries()
        check(!pending() && history.size < 100 && read(index, true) == null)
        val prefix = "${System.currentTimeMillis()} ${index + 1} $quote "
        record(history + (prefix + "pending"))
        val receipt = send(prompt)
        stage(index, receipt.image)
        record(history + (prefix + (receipt.cost ?: "unknown")))
    }

    companion object {
        const val MAX_PAGE = 512 * 1024
        const val MAX_MICROS = 100_000
        private val ENTRY = Regex("""[0-9]{1,19} [1-6] [0-9]{1,6} (pending|checked|unknown|[0-9]{1,4}(\.[0-9]{1,12})?)""")
    }
}

data class ApprovedBook(val digest: String, val pages: List<ByteArray>)

/** Call off the main thread with Context.noBackupFilesDir. Never creates files or opens a key. */
fun readApprovedBook(root: File): ApprovedBook? = snapshot(root) { it.decode() }

internal fun snapshot(root: File, validate: (Page) -> Unit): ApprovedBook? = runCatching {
    val book = Book(root)
    val digest = MessageDigest.getInstance("SHA-256")
    val pages = story.indices.map { index ->
        val page = requireNotNull(book.read(index))
        validate(page)
        digest.update(page.id.toByteArray(Charsets.US_ASCII))
        page.data
    }
    val version = digest.digest().joinToString("") { "%02x".format(it) }
    ApprovedBook(version, pages)
}.getOrNull()
