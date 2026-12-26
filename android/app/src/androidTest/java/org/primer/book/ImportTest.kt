package org.primer.book

import android.graphics.BitmapFactory
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.RandomAccessFile
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import primer.content.PackStore

class ImportTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val assets = instrumentation.context.assets
    private val target = instrumentation.targetContext
    private val keys = mapOf("test-v1" to target.assets.open("TEST.der").use { it.readBytes() })

    private fun decode(bytes: ByteArray): Boolean {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        if (bounds.outWidth != 480 || bounds.outHeight != 640 || bounds.outMimeType != "image/jpeg") return false
        val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return false
        return try {
            bitmap.width == 480 && bitmap.height == 640
        } finally {
            bitmap.recycle()
        }
    }

    private fun PackStore.install(name: String) = assets.open(name).use { install(it) }

    @Test fun signedImportAndRecovery() {
        val directory = java.nio.file.Files.createTempDirectory(target.cacheDir.toPath(), "import-test-").toFile()
        try {
            val store = PackStore(directory, keys, ::decode)
            assertNull(store.load())
            val demo = store.install("demo.primer")
            assertEquals(100, demo.pageCount)
            val expected = demo.page(99)
            val current = store.install("positive.primer")
            assertEquals(1, current.pageCount)
            val negatives = assets.list("")!!.filter {
                it.endsWith(".primer") && it !in setOf("positive.primer", "demo.primer", "initial.primer")
            }
            assertTrue("Expected at least 25 shared negatives", negatives.size >= 25)
            for (name in negatives) {
                assertThrows(name, IOException::class.java) { store.install(name) }
            }
            assertThrows(IOException::class.java) { store.install("demo.primer") }
            assertThrows(IOException::class.java) {
                store.install(object : InputStream() {
                    override fun read(): Int = throw IOException("Interrupted transfer")
                })
            }
            val reopened = PackStore(directory, keys, ::decode)
            assertArrayEquals(current.page(0), reopened.load()!!.page(0))
            RandomAccessFile(File(directory, "pack-1"), "rw").use { it.setLength(30) }
            val fallback = PackStore(directory, keys, ::decode).load()!!
            assertEquals(100, fallback.pageCount)
            assertArrayEquals(expected, fallback.page(99))
            assertEquals(demo.revision, reopened.rollback().revision)
            assertThrows(IOException::class.java) { reopened.install("positive.primer") }
            assertNull(PackStore(directory, emptyMap(), ::decode).load())
        } finally {
            directory.deleteRecursively()
        }
    }
}
