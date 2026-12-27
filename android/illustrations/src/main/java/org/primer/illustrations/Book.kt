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

data class Receipt(val image: ByteArray, val cost: String?)

/** Input comes from normalize(), which fully decodes and re-encodes the original.
 * Check baseline JPEG framing and dimensions again before storing or serving it. */
internal fun validate(data: ByteArray) {
    require(data.size in 32..Book.MAX_PAGE)
    fun byte(i: Int) = data[i].toInt() and 255
    fun word(i: Int) = byte(i) * 256 + byte(i + 1)
    require(word(0) == 0xffd8 && word(data.size - 2) == 0xffd9)
    var pos = 2
    var frame = false
    while (pos + 4 < data.size) {
        val marker = word(pos)
        val length = word(pos + 2)
        require(length >= 2 && pos + 2 + length < data.size - 2)
        when (marker) {
            0xffc0 -> {
                require(!frame && length == 17 && byte(pos + 4) == 8)
                require(word(pos + 5) == 640 && word(pos + 7) == 480 && byte(pos + 9) == 3)
                frame = true
            }
            0xffda -> {
                require(frame && length == 12)
                return
            }
            0xffdb, 0xffc4, 0xffdd, in 0xffe0..0xffef -> Unit
            else -> error("Invalid JPEG")
        }
        pos += length + 2
    }
    error("Missing JPEG scan")
}

class Book(private val root: File, private val convert: (ByteArray) -> ByteArray = { it }) {
    // The model belongs to the cache identity. A previous provider's receipts
    // and uncertain requests stay intact and can never be charged here.
    private fun source(index: Int) = File(root, "source-$index")
    private fun page(index: Int) = File(root, "page-$index")
    private fun charge(index: Int) = File(root, "charge-$index")

    fun image(index: Int): ByteArray? {
        require(index in story.indices)
        val file = page(index)
        if (Files.notExists(file.toPath())) return null
        val bytes = file.inputStream().use { bounded(it, MAX_PAGE + 43) }
        require(bytes.size > 43)
        val data = bytes.copyOfRange(43, bytes.size)
        require(String(bytes, 0, 43, Charsets.US_ASCII) == hash(index, data))
        validate(data)
        return data
    }

    private data class Charge(val micros: Int, val pending: Boolean)

    private fun charges() = story.indices.mapNotNull { index ->
        val file = charge(index)
        if (Files.notExists(file.toPath())) return@mapNotNull null
        val entry = file.inputStream().use { bounded(it, 32) }.decodeToString()
        val match = requireNotNull(ENTRY.matchEntire(entry))
        val micros = match.groupValues[2].toInt()
        require(micros in 0..MAX_MICROS)
        Charge(micros, match.groupValues[1] != "done" || !page(index).isFile)
    }

    fun status(): String {
        val entries = charges()
        val pages = story.indices.count { image(it) != null }
        return "pages=$pages/${story.size} pending=${entries.any { it.pending }} spendMicros=${entries.sumOf { it.micros }}"
    }

    internal fun syncDirectory() {
        if (System.getProperty("java.vm.name") == "Dalvik") {
            val fd = android.system.Os.open(root.path, android.system.OsConstants.O_RDONLY, 0)
            try { android.system.Os.fsync(fd) } finally { android.system.Os.close(fd) }
        } else {
            java.nio.channels.FileChannel.open(root.toPath()).use { it.force(true) }
        }
    }

    // Preserve a valid paid response until the normalized JPEG is durably stored.
    // A failed conversion is recoverable offline. An absent response never authorizes another POST.
    private fun finishPage(index: Int, changed: () -> Unit) {
        val journal = charge(index)
        val data = source(index).inputStream().use { bounded(it, 8 * 1024 * 1024 + 4) }
        require(data.size > 4)
        val spent = java.nio.ByteBuffer.wrap(data).int
        val reserved = journal.readText().substringAfter(' ').toInt()
        require(spent in 0..reserved && reserved <= MAX_MICROS)
        val jpeg = convert(data.copyOfRange(4, data.size))
        validate(jpeg)
        page(index).writeSafely(hash(index, jpeg).toByteArray() + jpeg)
        syncDirectory()
        journal.writeSafely("done $spent".toByteArray())
        syncDirectory()
        source(index).delete()
        changed()
    }

    /** Prepaid, signed APK assets never create a provider reservation or change an existing page. */
    fun seedMissing(load: (Int) -> ByteArray) {
        val pages = story.indices.filter {
            Files.notExists(page(it).toPath()) && Files.notExists(charge(it).toPath()) &&
                Files.notExists(source(it).toPath())
        }.associateWith { index ->
            val raw = load(index)
            require(raw.size in 1..8 * 1024 * 1024)
            val jpeg = convert(raw)
            validate(jpeg)
            hash(index, jpeg).toByteArray() + jpeg
        }
        for ((index, bytes) in pages) page(index).writeSafely(bytes)
        if (pages.isNotEmpty()) syncDirectory()
    }

    fun generateMissing(quote: () -> Int, send: (String) -> Receipt, changed: () -> Unit) {
        // Earlier builds kept a shared journal. Never assume those requests were free.
        check(Files.notExists(File(root, "charges").toPath()))
        // The first deployed build received a response for page 0 but lost it during
        // decoding. Its old-format reservation is spent in full. Never repeat it.
        val lostOpening = charge(0).let {
            it.length() == 13L && it.readText() == "pending 40000" && !page(0).exists()
        }
        for (index in story.indices) {
            if (index == 0 && lostOpening) continue
            val entries = charges()
            if (source(index).isFile && charge(index).isFile) {
                finishPage(index, changed)
                continue
            }
            if (image(index) != null) continue
            check(entries.drop(if (lostOpening) 1 else 0).none { it.pending })
            val price = quote()
            require(price in 1..MAX_MICROS && entries.sumOf { it.micros } + price <= 240_000)
            // Exclusive creation prevents a second worker or restarted process buying this scene.
            val journal = charge(index)
            check(journal.createNewFile())
            journal.writeSafely("reserved $price".toByteArray())
            syncDirectory()
            val receipt = send(story[index].prompt)
            val spent = receipt.cost?.let {
                require(COST.matches(it))
                it.toBigDecimal().movePointRight(6).setScale(0, java.math.RoundingMode.CEILING).intValueExact()
            } ?: price
            require(spent in 0..price)
            require(receipt.image.size in 1..8 * 1024 * 1024)
            source(index).writeSafely(java.nio.ByteBuffer.allocate(4 + receipt.image.size)
                .putInt(spent).put(receipt.image).array())
            syncDirectory()
            finishPage(index, changed)
        }
    }

    companion object {
        fun kleinDirectory(parent: File): File = directory(parent, "pip-klein-vision-1214-v1")
        fun flashDirectory(parent: File): File = directory(parent, "pip-recraft-v41-flash-v2-v1")
        fun museDirectory(parent: File): File = directory(parent, "pip-muse-image-2-v1")

        private fun directory(parent: File, name: String): File = File(parent, name).also {
            check(it.isDirectory || it.mkdir() || it.isDirectory)
        }

        const val MAX_PAGE = 512 * 1024
        const val MAX_MICROS = 40_000
        private val ENTRY = Regex("""(pending|reserved|done) ([0-9]{1,5})""")
        private val COST = Regex("""[0-9]{1,4}(\.[0-9]{1,12})?""")
    }
}
