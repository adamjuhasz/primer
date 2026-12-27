package org.primer.book

import android.app.Activity
import android.os.Handler
import android.os.Looper
import org.primer.illustrations.*
import primer.content.PageSource
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

class ConnectedApplication : StockApplication(), ReaderLibrary {
    @Volatile private var lastTurn: TurnTiming? = null
    private val cache by lazy {
        MapleBook.measured(noBackupFilesDir, ::convert) { lastTurn?.mark("$state-$it") }
    }
    fun timing() = lastTurn?.summary() ?: "idle"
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
            override val pageCount get() = maxOf(1, archive.count)
            override fun page(index: Int) = if (archive.count == 0) illustrate(0) else archive.page(index)
            override fun markFrame(page: Int, stage: String) =
                lastTurn?.takeIf { it.page == page }?.mark(stage) ?: false
            override fun requestNext(expected: Int, done: (Boolean) -> Unit) =
                expected == archive.count && expected > 0 && submit(expected, done)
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
    fun inferences(page: Int? = null) = cache.inferences(page)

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
        val timing = TurnTiming(page)
        lastTurn = timing
        state = "starting"
        worker.execute {
            var success = false
            try {
                timing.mark("worker")
                check(vault.saved())
                cache.advance(page, vault::load, ::lockedAndAwake) {
                    state = it
                    timing.mark(it)
                }
                timing.mark("ready")
                state = "complete"
                success = true
            } catch (_: BudgetPaused) {
                state = "budget-paused"
            } catch (e: CatalogUnavailable) {
                state = "http-${e.status}"
            } catch (_: Exception) {
                state = "stopped-$state"
            } finally {
                main.post {
                    timing.mark("main")
                    running.set(false)
                    done(success)
                }
            }
        }
        return true
    }
}
