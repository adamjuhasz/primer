package org.primer.book

import android.app.Activity
import android.os.Handler
import android.os.Looper
import org.primer.illustrations.*
import primer.content.PageSource
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/** All six local pictures are immediately readable. Each cached replacement has the same page index. */
class ConnectedApplication : StockApplication(), ReaderLibrary {
    private val previous by lazy { Book(noBackupFilesDir) }
    private val muse by lazy { Book(Book.museDirectory(noBackupFilesDir)) }
    @Volatile private var seedFailed = false
    private val cache by lazy {
        val directory = Book.flashDirectory(noBackupFilesDir)
        // Optional local benchmark images. No host publisher, import endpoint or startup network.
        if (assets.list("flash-v2")?.isNotEmpty() == true) {
            runCatching {
                Book(directory) { normalize(it) }.seedMissing { page ->
                    assets.open("flash-v2/F02-${page + 1}.webp").use { it.readBytes() }
                }
            }.onFailure {
                seedFailed = true
                state = "seed-failed"
            }
        }
        Book(directory) { raw -> normalize(raw) { state = it }.also { state = "caching" } }
    }
    private val vault by lazy { Vault(noBackupFilesDir) }
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private var reader: BookActivity? = null
    private val running = AtomicBoolean()
    @Volatile private var state = "offline"

    override fun pages() = object : PageSource {
        override val packId = "pip-pocket-moon-1"
        override val revision = 1
        override val pageCount = story.size
        override fun page(index: Int) = runCatching { cache.image(index) }.getOrNull()
            ?: runCatching { muse.image(index) }.getOrNull()
            ?: runCatching { previous.image(index) }.getOrNull() ?: illustrate(index)
    }

    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        if (activity is BookActivity) {
            reader = activity
        }
    }

    override fun onActivityDestroyed(activity: Activity) {
        if (activity === reader) reader = null
        super.onActivityDestroyed(activity)
    }

    fun status() = "keyStored=${vault.saved()} state=$state " +
        runCatching { cache.status() }.getOrDefault("cache=invalid")

    fun provision(value: String) {
        check(lockedAndAwake() && !vault.saved() && !noBackupFilesDir.resolve("charges").exists())
        vault.save(value)
        check(vault.load() == value)
        generate()
    }

    // Only an explicit shell request can start this fixed job. No generation on
    // wake, process recovery, navigation, app install or network reconnection.
    fun generate() {
        check(vault.saved() && running.compareAndSet(false, true))
        state = "starting"
        worker.execute {
            try {
                check(lockedAndAwake())
                val active = cache
                check(!seedFailed)
                val router = Router()
                var tested = false
                active.generateMissing({
                    if (!tested) {
                        normalize(illustrate(0)) { state = "probe-$it" }
                        tested = true
                    }
                    state = "pricing"
                    check(lockedAndAwake())
                    router.quote()
                }, { prompt ->
                    state = "request"
                    router.generate(vault.load(), prompt) {
                        state = "received"
                        it
                    }
                }, { main.post { reader?.refreshPictures() } })
                state = if (cache.status().contains("pending=true")) "partial" else "complete"
            } catch (e: CatalogUnavailable) {
                state = "http-${e.status}"
            } catch (e: Exception) {
                // Never log provider bodies, prompts or keys. A pending reservation blocks automatic retries.
                state = "stopped-$state"
            } finally {
                running.set(false)
            }
        }
    }
}
