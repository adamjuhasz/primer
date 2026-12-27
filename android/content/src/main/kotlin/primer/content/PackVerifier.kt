package primer.content

import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.security.GeneralSecurityException
import java.security.KeyFactory
import java.security.MessageDigest
import java.security.Signature
import java.security.spec.X509EncodedKeySpec

internal const val ARCHIVE_LIMIT = 60 * 1024 * 1024
internal const val PAGE_LIMIT = 512 * 1024

internal fun checkPack(condition: Boolean) {
    if (!condition) throw IOException("Invalid or unsupported content pack")
}

internal fun sha256(bytes: ByteArray): ByteArray = MessageDigest.getInstance("SHA-256").digest(bytes)

internal class Page(val offset: Long, val size: Int, val hash: ByteArray)

/** Read-only snapshot for navigation. Archive verification still returns a concrete Book. */
interface PageSource {
    val packId: String
    val revision: Int
    val pageCount: Int
    fun page(index: Int): ByteArray
}

class Book internal constructor(
    private val file: File,
    override val packId: String,
    override val revision: Int,
    val title: String,
    private val pages: List<Page>,
    internal val manifestHash: String,
) : PageSource {
    override val pageCount get() = pages.size

    internal fun at(file: File) = Book(file, packId, revision, title, pages, manifestHash)

    override fun page(index: Int): ByteArray {
        checkPack(index in pages.indices)
        val page = pages[index]
        val bytes = ByteArray(page.size)
        RandomAccessFile(file, "r").use {
            it.seek(page.offset)
            it.readFully(bytes)
        }
        checkPack(sha256(bytes).contentEquals(page.hash))
        return bytes
    }
}

internal val packIdPattern = Regex("[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")

// Match the exact wire grammar. Escapes, duplicates, extra fields and whitespace
// have no alternate interpretation, and every repetition consumes a whole page.
private val header = Regex(
    """\{"schemaVersion":1,"packId":"($packIdPattern)","revision":([1-9][0-9]{0,9}),"keyId":"[a-z][a-z0-9-]{0,31}","title":"((?:[^"\\]|\\["\\]){1,80})","pages":\["""
)
private val entry = Regex(
    """,?\{"id":"(page-[0-9]{3})","path":"pages/\1\.jpg","sha256":"([0-9a-f]{64})","bytes":([1-9][0-9]{0,5}),"width":480,"height":640,"mime":"image/jpeg"\}"""
)

internal class ManifestHeader(val packId: String, val revision: Int, val title: String, val pagesOffset: Int)

internal fun parseHeader(json: String): ManifestHeader {
    val head = header.matchAt(json, 0) ?: throw IOException("Invalid manifest")
    val revision = head.groupValues[2].toIntOrNull() ?: throw IOException("Invalid revision")
    val title = head.groupValues[3].replace("\\\"", "\"").replace("\\\\", "\\")
    checkPack(title == title.trim())
    return ManifestHeader(head.groupValues[1], revision, title, head.range.last + 1)
}

class PackVerifier(keys: Map<String, ByteArray>, private val decode: (ByteArray) -> Boolean) {
    private val trusted = keys.mapValues { it.value.copyOf() }

    // Only the bounded, ASCII key selector is consulted before authentication.
    private val selector = Regex(
        """\{"schemaVersion":1,"packId":"$packIdPattern","revision":[1-9][0-9]{0,9},"keyId":"([a-z][a-z0-9-]{0,31})","""
    )

    fun verify(file: File): Book = try {
        RandomAccessFile(file, "r").use { reader ->
            checkPack(reader.length() in 1..ARCHIVE_LIMIT.toLong())
            val archive = Archive(reader)
            val manifest = archive.read("manifest.json", 256 * 1024)
            val signature = archive.read("manifest.sig", 72)
            checkPack(manifest.all { it.toInt() in 32..126 })
            val json = String(manifest, Charsets.US_ASCII)
            val keyId = selector.matchAt(json, 0)?.groupValues?.get(1) ?: throw IOException("Invalid key ID")
            verifySignature(manifest, signature, keyId)
            val head = parseHeader(json)
            val pages = mutableListOf<Page>()
            var cursor = head.pagesOffset
            while (!json.startsWith("]}", cursor)) {
                checkPack(pages.size < 100 && (json.getOrNull(cursor) == ',') == pages.isNotEmpty())
                val match = entry.matchAt(json, cursor) ?: throw IOException("Invalid page")
                val id = "page-" + (pages.size + 1).toString().padStart(3, '0')
                checkPack(match.groupValues[1] == id)
                val bytes = archive.read("pages/$id.jpg", PAGE_LIMIT)
                val digest = sha256(bytes)
                checkPack(bytes.size == match.groupValues[3].toInt() && digest.hex() == match.groupValues[2])
                checkJpeg(bytes)
                checkPack(decode(bytes))
                pages.add(Page(reader.filePointer - bytes.size, bytes.size, digest))
                cursor = match.range.last + 1
            }
            checkPack(cursor + 2 == json.length && pages.isNotEmpty())
            archive.finish()
            Book(file, head.packId, head.revision, head.title, pages, sha256(manifest).hex())
        }
    } catch (e: GeneralSecurityException) {
        throw IOException("Invalid pack signature", e)
    } catch (e: RuntimeException) {
        throw IOException("Invalid pack or decoder failure", e)
    }

    private fun verifySignature(manifest: ByteArray, signature: ByteArray, keyId: String) {
        val key = trusted[keyId] ?: throw IOException("No trusted key")
        // id-ecPublicKey, prime256v1, uncompressed point.
        checkPack(key.size == 91 && key.copyOf(27).hex() == "3059301306072a8648ce3d020106082a8648ce3d03010703420004")
        val publicKey = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(key))
        checkDer(signature)
        val verifier = Signature.getInstance("SHA256withECDSA")
        verifier.initVerify(publicKey)
        verifier.update(manifest)
        checkPack(verifier.verify(signature))
    }
}

private fun ByteArray.hex(): String = joinToString("") { (it.toInt() and 255).toString(16).padStart(2, '0') }

// Some providers accept a valid DER prefix with trailing bytes.
private fun checkDer(signature: ByteArray) {
    checkPack(signature.size in 8..72 && signature[0].toInt() == 48 && signature[1].toInt() == signature.size - 2)
    var position = 2
    repeat(2) {
        checkPack(position + 2 < signature.size && signature[position].toInt() == 2)
        val length = signature[position + 1].toInt()
        position += 2
        checkPack(length in 1..33 && position + length <= signature.size && signature[position] >= 0)
        if (signature[position].toInt() == 0) {
            checkPack(length > 1 && signature[position + 1] < 0)
        }
        position += length
    }
    checkPack(position == signature.size)
}
