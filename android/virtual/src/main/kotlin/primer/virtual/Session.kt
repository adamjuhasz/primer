package primer.virtual

import java.awt.image.BufferedImage
import java.io.File
import primer.Event
import primer.Mode
import primer.Reader
import primer.content.Book
import primer.content.PackVerifier

/** Host-only experiment. The display process owns the last complete frame.
 * The JPEG worker cannot navigate, open a window, or replace a partial frame.
 */
class Session internal constructor(
    pack: File,
    key: File,
    private val bookmark: Bookmark? = null,
    private val millis: () -> Long = { System.nanoTime() / 1_000_000 },
) : AutoCloseable {
    internal val worker = Worker()
    private var displayed = fallback()
    private var book: Book? = null
    internal var reader = Reader().reduce(Event.Resume)
        private set
    private var last = millis()

    init {
        try {
            require(key.length() == 91L)
            val source = PackVerifier(mapOf("test-v1" to key.readBytes())) {
                worker.decode(it, render = false)
                true
            }.verify(pack)
            book = source
            show(reader.reduce(Event.ImportCommitted(source.pageCount, bookmark?.read(source) ?: 0)))
        } catch (_: Exception) { failClosed() }
    }

    fun frame(): BufferedImage = displayed

    private fun failClosed() {
        book = null
        reader = reader.reduce(Event.ImportCommitted(0))
        displayed = fallback()
        worker.close()
    }

    private fun show(next: Reader) {
        if (next.mode == Mode.PAGE) {
            val data = checkNotNull(book).page(next.index)
            val frame = checkNotNull(worker.decode(data, render = true))
            displayed = frame
            reader = next.reduce(Event.DecodeSucceeded(next.index))
        } else {
            if (next.mode == Mode.END) displayed = ending()
            reader = next
        }
    }

    fun dispatch(event: Event): Boolean {
        require(event == Event.Tap || event == Event.WheelNext || event == Event.WheelPrevious ||
            event == Event.Wake || event == Event.SleepRequested)
        val now = millis()
        val next = reader.reduce(Event.ClockAdvance(now - last)).reduce(event)
        last = now
        if (next.index == reader.index) {
            val changed = next.visible != reader.visible
            reader = next
            return changed
        }
        try {
            show(next)
            bookmark?.save(checkNotNull(book), reader.index)
        } catch (_: java.io.IOException) {
            // A failed save keeps the earlier position. A failed decode must close the book.
            if (reader.index != next.index) failClosed()
        } catch (_: Exception) { failClosed() }
        return true
    }

    override fun close() = worker.close()
}

fun main(args: Array<String>) {
    val root = File(System.getProperty("primer.root"))
    val selected = System.getenv("PACK")?.takeIf { it.isNotBlank() } ?: "fixtures/packs/demo.primer"
    val pack = root.resolve(selected)
    require(java.nio.file.Files.isRegularFile(pack.toPath(), java.nio.file.LinkOption.NOFOLLOW_LINKS)) {
        "Choose a local TEST book file"
    }
    val key = root.resolve("contracts/TEST.der")
    if (args.contentEquals(arrayOf("--smoke"))) {
        Session(pack, key).use {
            check(it.reader.ready && it.reader.count == 100)
            val opening = it.frame()
            it.worker.killForTest()
            check(it.frame() === opening && it.dispatch(Event.Tap))
            check(it.reader.ready && it.reader.index == 1 && it.frame() !== opening)
            println("Verified 100 TEST pages, opening frame and decoder restart")
        }
        return
    }
    val position = System.getProperty("primer.bookmark")?.let(::File)
        ?: root.resolve(".local/virtual/position")
    openWindow(Session(pack, key, Bookmark(position)))
}
