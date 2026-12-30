package org.primer.book
import android.app.Application
import android.content.Context
import android.content.res.Resources
import android.graphics.Canvas
import android.view.KeyEvent
import primer.Event
import primer.content.PageSource
import java.util.concurrent.CompletableFuture
internal object R {
    object drawable { const val primer_cover = 0 }
    object font { const val primer_story = 1 }
}

@org.robolectric.annotation.Implements(Resources::class)
class FontResources {
    @org.robolectric.annotation.Implementation
    fun getFont(id: Int): android.graphics.Typeface {
        check(id == R.font.primer_story)
        return android.graphics.Typeface.createFromFile(System.getProperty("reader.font"))
    }
}
class ReaderApp : Application(), ReaderLibrary {
    override val diagnostics = ReaderDiagnostics(android.os.SystemClock::elapsedRealtime)
    override fun pages() = Edition.source as PageSource
    override fun exitToLauncher(activity: BookActivity) = false
}
internal object Edition {
    const val requiresLock = false
    lateinit var source: FakeStory
    fun enter(activity: BookActivity, verified: (Boolean) -> Unit) = verified(true)
    fun open(context: Context): PageSource = source
    fun fault(e: Exception): Nothing = throw e
    fun trace(line: String) {}
    fun key(code: Int) = when (code) {
        KeyEvent.KEYCODE_VOLUME_UP -> Event.WheelNext
        KeyEvent.KEYCODE_VOLUME_DOWN -> Event.WheelPrevious
        else -> null
    }
}
internal class FakeStory : GrowingStory {
    override val packId = "host"
    override val revision = 1
    override val pageCount = 18
    override fun isSetEnd(page: Int) = page == 7 || page == 15
    private val pages = List(pageCount) { org.primer.illustrations.illustrate(it) }
    override fun page(index: Int) = pages[index]
    override fun publishPosition(page: Int) = true
    override fun restorePosition(slot: Int) = slot
    override fun createSound(): GenerationSound? = null
    override fun createNarration() = player
    override fun hasIllustration(page: Int) = true
    var preview = true
    override fun hasPreview(page: Int) = preview && page + 1 < pageCount
    override fun markFrame(page: Int, stage: String): Boolean {
        return false
    }
    override fun neighbor(page: Int, forward: Boolean) = (if (forward) page + 1 else page - 1)
        .takeIf { it in pages.indices }
    val requests = mutableListOf<Pair<Int, Boolean>>()
    val visits = mutableListOf<Int>()
    override fun pageVisible(page: Int) { visits += page }
    var defer = false
    var pending: (() -> Unit)? = null
    var cancellation: CompletableFuture<Unit>? = null
    override fun requestNext(from: Int, idea: String?, automatic: Boolean,
        cancelled: CompletableFuture<Unit>, current: () -> Boolean, done: (Boolean) -> Unit): Boolean {
        check(current())
        if (from + 1 >= pageCount) return false
        requests += from to automatic
        cancellation = cancelled
        if (defer) pending = { done(true) } else done(true)
        return true
    }
    val player = FakePlayer()
}
internal class FakePlayer : PageNarration {
    val plays = mutableListOf<Int>()
    override var busy = false
    var callback: (() -> Unit)? = null
    override fun play(page: Int, completed: () -> Unit) {
        check(!busy)
        plays += page
        busy = true
        callback = completed
    }
    fun complete() {
        check(busy)
        busy = false
        checkNotNull(callback).invoke()
    }
    override fun stop() { busy = false }
    override fun release() { stop() }
}
