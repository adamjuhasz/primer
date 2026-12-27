package org.primer.book

import android.app.Activity
import android.os.Handler
import android.os.Looper
import org.primer.illustrations.*
import primer.content.PageSource
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

class ConnectedApplication : StockApplication(), ReaderLibrary {
    private val cache by lazy { MapleBook(noBackupFilesDir, ::convert) }
    private fun convert(bytes: ByteArray) = normalize(bytes)
    private val vault by lazy { Vault(noBackupFilesDir) }
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private var reader: BookActivity? = null
    private val running = AtomicBoolean()
    @Volatile private var state = "offline"

    override fun pages(): PageSource {
        // Edition.open runs on the storage worker, including initial archive verification.
        val archive = cache
        return object : GrowingStory {
            override val packId = "maple-star-v1"
            override val revision = 1
            override val limit = archive.limit
            override val pageCount get() = maxOf(1, archive.count)
            override fun page(index: Int) = if (archive.count == 0) illustrate(0) else archive.page(index)
            override fun label(page: Int, x: Float, y: Float) = archive.label(page, x, y)
            override fun requestNext(expected: Int, done: (Boolean) -> Unit) =
                expected == archive.count && expected in 1 until limit && submit(expected, done)
        }
    }

    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        if (activity is BookActivity) reader = activity
    }

    override fun onActivityDestroyed(activity: Activity) {
        if (activity === reader) reader = null
        super.onActivityDestroyed(activity)
    }

    fun status() = "keyStored=${vault.saved()} state=$state " +
        runCatching { cache.status() }.getOrDefault("cache=invalid")

    fun details() = runCatching { cache.details() }.getOrDefault("invalid")

    fun provision(value: String) {
        check(lockedAndAwake() && !vault.saved() && !noBackupFilesDir.resolve("charges").exists())
        vault.save(value)
        check(vault.load() == value)
        generate()
    }

    // Only the privileged setup command can purchase the opening and activate this run.
    fun generate() {
        check(vault.saved() && cache.count == 0 && submit(0) { if (it) reader?.refreshPictures() })
    }

    private fun submit(page: Int, done: (Boolean) -> Unit): Boolean {
        if (!running.compareAndSet(false, true)) return false
        state = "starting"
        worker.execute {
            var success = false
            try {
                check(vault.saved())
                cache.advance(page, vault::load, ::lockedAndAwake) { state = it }
                state = "complete"
                success = true
            } catch (e: CatalogUnavailable) {
                state = "http-${e.status}"
            } catch (_: Exception) {
                state = "stopped-$state"
            } finally {
                main.post {
                    running.set(false)
                    done(success)
                }
            }
        }
        return true
    }
}
