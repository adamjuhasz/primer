package primer.virtual

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import primer.content.Book

/** Local to this preview. No image, account data or wall-clock activity history. */
internal class Bookmark(private val file: File) {
    fun read(book: Book): Int {
        if (!Files.isRegularFile(file.toPath(), NOFOLLOW_LINKS)) return 0
        return try {
            val bytes = file.inputStream().use { it.readNBytes(81) }
            val record = bytes.toString(Charsets.US_ASCII)
            val prefix = "${book.packId}/${book.revision}/"
            if (bytes.size > 80 || !record.startsWith(prefix)) return 0
            record.removePrefix(prefix).toIntOrNull()?.takeIf { it in 0..book.pageCount } ?: 0
        } catch (_: IOException) { 0 }
    }

    fun save(book: Book, page: Int) {
        require(page in 0..book.pageCount)
        val folder = file.absoluteFile.parentFile.toPath()
        Files.createDirectories(folder)
        val tmp = Files.createTempFile(folder, "position-", ".tmp")
        try {
            FileOutputStream(tmp.toFile()).use {
                it.write("${book.packId}/${book.revision}/$page".toByteArray(Charsets.US_ASCII))
                it.fd.sync()
            }
            Files.move(tmp, file.toPath(), ATOMIC_MOVE, REPLACE_EXISTING)
        } finally { Files.deleteIfExists(tmp) }
    }
}
