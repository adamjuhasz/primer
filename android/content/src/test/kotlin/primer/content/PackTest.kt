package primer.content

import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.RandomAccessFile
import java.security.KeyPairGenerator
import javax.imageio.ImageIO
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class PackTest {
    @get:Rule val temp = TemporaryFolder()
    private val root = File(System.getProperty("primer.root"))
    private val vectors = File(root, "contracts/vectors")
    private val positive = File(vectors, "positive.primer")
    private val demo = File(root, "fixtures/packs/demo.primer")
    private val initial = File(root, "fixtures/packs/initial.primer")
    private val keys = mapOf("test-v1" to File(root, "contracts/TEST.der").readBytes())

    private fun decode(bytes: ByteArray): Boolean {
        val image = ImageIO.read(bytes.inputStream()) ?: return false
        return image.width == 480 && image.height == 640
    }

    private fun store(folder: File) = PackStore(folder, keys, ::decode)
    private fun PackStore.install(file: File) = file.inputStream().use { install(it) }
    private fun rejected(action: () -> Unit) = assertThrows(IOException::class.java, action)

    @Test fun sharedVectors() {
        val verifier = PackVerifier(keys, ::decode)
        assertEquals(1, verifier.verify(positive).pageCount)
        val negatives = vectors.listFiles()!!.filter { it.extension == "primer" && it != positive }
        assertTrue("Need 25 negatives, found ${negatives.size}", negatives.size >= 25)
        for (file in negatives) {
            assertThrows(file.name, IOException::class.java) { verifier.verify(file) }
        }
    }

    @Test fun allPagesAndRandomAccess() {
        val book = PackVerifier(keys, ::decode).verify(demo)
        assertEquals(100, book.pageCount)
        for (index in 99 downTo 0) assertTrue(decode(book.page(index)))
        rejected { book.page(-1) }
        rejected { book.page(100) }
    }

    @Test fun keysAndDecoderFailClosed() {
        val wrong = KeyPairGenerator.getInstance("EC").apply { initialize(256) }.generateKeyPair()
        for (trust in listOf(emptyMap(), mapOf("test-v1" to wrong.public.encoded), mapOf("test-v1" to byteArrayOf(0)))) {
            rejected { PackVerifier(trust, ::decode).verify(positive) }
        }
        rejected { PackVerifier(keys) { false }.verify(positive) }
        rejected { PackVerifier(keys) { error("Decoder failed") }.verify(positive) }
    }

    @Test fun failedImportsPreserveCurrent() {
        val dir = temp.newFolder()
        val store = store(dir)
        val active = store.install(demo)
        val expected = active.page(0)
        val bytes = positive.readBytes()
        for (length in listOf(0, 1, 29, 30, bytes.size / 2, bytes.size - 1)) {
            rejected { store.install(bytes.inputStream(0, length)) }
        }
        for (offset in listOf(4, 6, 8, 14, 18, 22, 26, 28, 30, bytes.size - 22, bytes.size - 1)) {
            val changed = bytes.copyOf()
            changed[offset] = (changed[offset].toInt() xor 1).toByte()
            rejected { store.install(changed.inputStream()) }
        }
        rejected { store.install((bytes + 0.toByte()).inputStream()) }
        store.available = { 0 }
        rejected { store.install(positive) }
        store.available = { Long.MAX_VALUE }
        rejected {
            store.install(object : InputStream() {
                override fun read(): Int = throw IOException("Interrupted transfer")
            })
        }
        assertArrayEquals(expected, store(dir).load()!!.page(0))
    }

    @Test fun interruptionAtEveryBoundary() {
        for (step in Step.entries) {
            val dir = temp.newFolder()
            val store = store(dir)
            val old = store.install(initial)
            store.checkpoint = { if (it == step) throw IOException("Interrupted at $it") }
            rejected { store.install(positive) }
            val reopened = store(dir)
            val expected = if (step == Step.COMMITTED) 2 else old.revision
            assertEquals(step.name, expected, reopened.load()!!.revision)
            if (step != Step.COMMITTED) assertEquals(1, reopened.install(positive).pageCount)
            assertEquals(old.revision, reopened.rollback().revision)
            rejected { reopened.install(positive) }
        }
    }

    @Test fun firstInstallCanRetryAfterOrphanedSlot() {
        val dir = temp.newFolder()
        val store = store(dir)
        store.checkpoint = { if (it == Step.SLOT_READY) throw IOException("Interrupted") }
        rejected { store.install(positive) }
        val retry = store(dir)
        assertNull(retry.load())
        assertEquals(1, retry.install(positive).pageCount)
        rejected { retry.rollback() }
    }

    @Test fun signedSlotReplacementCannotBypassRevisionHistory() {
        val dir = temp.newFolder()
        val store = store(dir)
        store.install(initial)
        store.install(positive)
        initial.copyTo(File(dir, "pack-1"), overwrite = true)
        assertEquals(1, store.load()!!.revision)
        positive.copyTo(File(dir, "pack-0"), overwrite = true)
        assertNull(store.load())
        rejected { store.rollback() }
        rejected { store.install(initial) }
    }

    @Test fun activeCorruptionFallsBackAndStaleRevisionsStayBlocked() {
        val dir = temp.newFolder()
        val store = store(dir)
        val first = store.install(initial)
        val second = store.install(positive)
        assertEquals(first.packId, second.packId)
        assertTrue(second.revision > first.revision)
        rejected { store.install(initial) }
        rejected { store.install(positive) }
        val bytes = second.page(0)
        RandomAccessFile(File(dir, "pack-1"), "rw").use {
            val offset = it.length() - bytes.size - 200
            it.seek(offset)
            it.write(it.read() xor 1)
        }
        rejected { second.page(0) }
        assertEquals(first.revision, store(dir).load()!!.revision)
        assertEquals(first.revision, store.rollback().revision)
        rejected { store.rollback() }
        rejected { store.install(positive) }
        File(dir, "state").writeText("broken")
        assertNull(store.load())
        rejected { store.install(positive) }
    }
}
