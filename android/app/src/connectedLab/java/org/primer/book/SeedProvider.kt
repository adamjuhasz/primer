package org.primer.book

import android.content.ContentProvider
import android.content.ContentValues
import android.database.MatrixCursor
import android.net.Uri
import android.os.Binder
import android.os.ParcelFileDescriptor
import android.system.Os
import android.system.OsConstants
import android.system.StructPollfd
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.util.concurrent.atomic.AtomicBoolean

/** Supervised shell only. No credential readback or arbitrary file paths. */
class SeedProvider : ContentProvider() {
    private val receiving = AtomicBoolean()
    private val app get() = requireNotNull(context).applicationContext as ConnectedApplication

    override fun onCreate() = true
    override fun getType(uri: Uri): String? = null

    private fun checkCaller(uri: Uri, path: String) {
        check(Binder.getCallingUid() == 2000 && uri.toString() == "content://org.primer.book.setup/$path")
    }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        if (ALLOW_SHELL_HISTORY && mode == "r") {
            val name = requireNotNull(uri.lastPathSegment)
            val id = historyId(uri)
            checkCaller(uri, "${prefix(id)}/$name")
            check(name.matches(Regex("(0|[1-9][0-9]{0,8})-(raw|page)")))
            val dir = app.noBackupFilesDir.toPath().resolve(app.archive(id).folder)
            val image = dir.resolve(name)
            check(Files.isDirectory(dir, NOFOLLOW_LINKS)) { "Archive unavailable" }
            check(Files.isRegularFile(image, NOFOLLOW_LINKS)) { "Image unavailable" }
            return ParcelFileDescriptor.open(image.toFile(), ParcelFileDescriptor.MODE_READ_ONLY)
        }
        checkCaller(uri, "maple-credential")
        check(mode == "w" && !app.noBackupFilesDir.resolve("router.bin").exists())
        check(receiving.compareAndSet(false, true))
        val (read, write) = ParcelFileDescriptor.createPipe()
        Thread({
            val bytes = ByteArray(74)
            try {
                ParcelFileDescriptor.AutoCloseInputStream(read).use { input ->
                    val poll = StructPollfd().apply {
                        fd = read.fileDescriptor
                        events = OsConstants.POLLIN.toShort()
                    }
                    var count = 0
                    while (count < bytes.size) {
                        check(Os.poll(arrayOf(poll), 5000) == 1)
                        val n = input.read(bytes, count, bytes.size - count)
                        if (n < 0) break
                        count += n
                    }
                    check(count == 73)
                    app.provision(String(bytes, 0, count, Charsets.US_ASCII))
                }
            } catch (_: Exception) {
                // Failure is observable only as an unprovisioned status.
            } finally {
                bytes.fill(0)
                receiving.set(false)
            }
        }, "primer-setup").start()
        return write
    }

    private fun historyId(uri: Uri): Int? {
        if (uri.pathSegments.getOrNull(1) != "story") return null
        return requireNotNull(uri.pathSegments.getOrNull(2)?.toIntOrNull()).also { require(it >= 0) }
    }
    private fun prefix(id: Int?) = if (id == null) "inferences" else "inferences/story/$id"

    override fun query(uri: Uri, projection: Array<out String>?, selection: String?,
                       selectionArgs: Array<out String>?, sortOrder: String?): MatrixCursor {
        if (ALLOW_SHELL_HISTORY && uri.lastPathSegment == "diagnostics") {
            checkCaller(uri, "diagnostics")
            return MatrixCursor(arrayOf("event")).apply {
                app.diagnostics?.snapshot()?.forEach { addRow(arrayOf(it)) }
            }
        }
        if (ALLOW_SHELL_HISTORY && uri.pathSegments.firstOrNull() == "inferences") {
            val id = historyId(uri)
            val path = prefix(id)
            val page = if (uri.pathSegments.size == (if (id == null) 1 else 3)) null else
                requireNotNull(uri.lastPathSegment?.toIntOrNull()).also { require(it > 0) }
            checkCaller(uri, if (page == null) path else "$path/$page")
            return MatrixCursor(arrayOf("inference")).apply {
                app.archive(id).inferences(page).forEach { addRow(arrayOf(it)) }
            }
        }
        if (uri.lastPathSegment == "timing") {
            checkCaller(uri, "timing")
            return MatrixCursor(arrayOf("timing")).apply { addRow(arrayOf(app.timing())) }
        }
        if (ALLOW_SHELL_HISTORY && uri.lastPathSegment == "screening") {
            checkCaller(uri, "screening")
            return MatrixCursor(arrayOf("checks")).apply { addRow(arrayOf(app.details())) }
        }
        checkCaller(uri, "status")
        return MatrixCursor(arrayOf("summary")).apply { addRow(arrayOf(app.status())) }
    }
    override fun insert(uri: Uri, values: ContentValues?): Uri {
        checkCaller(uri, "start-maple")
        check(values != null && values.size() == 1 && values.getAsString("book") == "maple-star-v1")
        app.generate()
        return uri
    }
    override fun update(uri: Uri, values: ContentValues?, selection: String?, args: Array<out String>?): Int =
        throw UnsupportedOperationException()
    override fun delete(uri: Uri, selection: String?, args: Array<out String>?): Int =
        throw UnsupportedOperationException()
}
