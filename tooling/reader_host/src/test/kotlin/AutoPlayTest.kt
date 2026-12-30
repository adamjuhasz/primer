package org.primer.book
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Bundle
import android.os.Looper
import android.view.KeyEvent
import android.view.MotionEvent
import android.os.SystemClock
import org.junit.*
import org.junit.runner.RunWith
import org.junit.Assert.*
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.*
import org.robolectric.android.controller.ActivityController
import org.robolectric.shadows.ShadowNativeBitmap
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = Config.NONE, shadows = [FontResources::class], application = ReaderApp::class, qualifiers = "w480dp-h640dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class AutoPlayTest {
    private val loop get() = shadowOf(Looper.getMainLooper())
    private lateinit var controller: ActivityController<BookActivity>
    private val host get() = controller.get()
    private lateinit var view: PageView
    private lateinit var story: FakeStory
    private val player get() = story.player
    private lateinit var frame: Bitmap
    private lateinit var canvas: Canvas

    @Before fun setup() {
        story = FakeStory()
        Edition.source = story
        controller = Robolectric.buildActivity(BookActivity::class.java).create(Bundle()).start().resume().visible()
        controller.windowFocusChanged(true)
        view = host.findViewById<android.view.ViewGroup>(android.R.id.content).getChildAt(0) as PageView
        view.layout(0, 0, 480, 640)
        frame = Bitmap.createBitmap(480, 640, Bitmap.Config.ARGB_8888)
        assertEquals(ShadowNativeBitmap::class.java, shadowOf(frame).javaClass)
        canvas = Canvas(frame)
        waitFor { host.activeReader() && host.cachedBytes >= 2 * 480 * 640 * 4 }
        draw()
        assertEquals(listOf(0), story.visits)
        org.robolectric.shadows.ShadowChoreographer.setPaused(true)
        org.robolectric.shadows.ShadowChoreographer.setFrameDelay(Duration.ofMillis(16))
    }

    @After fun teardown() {
        if (::controller.isInitialized) {
            val trace = (host.application as ReaderApp).diagnostics
            controller.pause().stop().destroy()
            assertTrue(ReaderReplay.verify(trace.snapshot()) > 0)
        }
        if (::frame.isInitialized) frame.recycle()
    }

    private fun waitFor(condition: () -> Boolean) {
        repeat(1000) {
            loop.idle()
            if (condition()) return
            Thread.sleep(3)
        }
        fail("Timed out: ${host.reader}, focus=${host.hasWindowFocus()}, cache=${host.cachedBytes}, active=${host.activeReader()}")
    }

    private fun draw() {
        view.draw(canvas)
        loop.idle()
    }
    private fun time(ms: Long) = loop.idleFor(Duration.ofMillis(ms))

    private fun tap() {
        view.performClick()
        loop.idle()
    }

    private fun wheel(code: Int = KeyEvent.KEYCODE_VOLUME_UP) {
        assertTrue(host.onKeyUp(code, KeyEvent(KeyEvent.ACTION_UP, code)))
        loop.idle()
    }

    private fun finishTurn(page: Int) {
        waitFor { host.reader.index == page && host.reader.ready }
        assertTrue(view.flipping)
        assertFalse(player.busy)
        time(450)
        draw()
        assertTrue(view.flipping)
        assertFalse(player.busy)
        org.robolectric.shadows.ShadowChoreographer.setPaused(false)
        time(700)
        org.robolectric.shadows.ShadowChoreographer.setPaused(true)
        assertFalse(view.flipping)
        draw()
        assertEquals(page, player.plays.last())
        assertTrue(player.busy)
        waitFor { host.cachedBytes >= (if (page == 17) 2 else 3) * 480 * 640 * 4 }
    }

    @Test fun naturalCompletionMovesOnceAndWaitsForTheNextFrame() {
        tap()
        finishTurn(1)
        val stale = player.callback!!
        time(3000)
        tap()
        assertEquals(listOf(0 to false), story.requests)
        assertEquals(1, host.reader.index)
        player.complete()
        stale()
        loop.idle()
        assertEquals(listOf(0 to false, 1 to true), story.requests)
        finishTurn(2)
        stale()
        assertEquals(2, host.reader.index)
        player.complete()
        finishTurn(3)
        assertEquals(listOf(0, 1, 2, 3), story.visits)
        assertEquals(listOf(1, 2, 3), player.plays)
    }

    @Test fun wheelPausesWithoutSkippingAndTapRestarts() {
        tap()
        finishTurn(1)
        wheel()
        assertTrue(player.busy)
        assertEquals(1, host.reader.index)
        player.complete()
        time(4000)
        draw()
        assertEquals(1, host.reader.index)
        assertEquals(listOf(0 to false), story.requests)
        tap()
        finishTurn(2)
        player.complete()
        finishTurn(3)
        assertEquals(listOf(0 to false, 1 to false, 2 to true), story.requests)
    }

    @Test fun focusLossCancelsPlaybackAndIgnoresStaleCompletion() {
        tap()
        finishTurn(1)
        val stale = player.callback!!
        controller.windowFocusChanged(false)
        assertFalse(player.busy)
        controller.windowFocusChanged(true)
        stale()
        time(3000)
        draw()
        assertEquals(1, host.reader.index)
        assertEquals(listOf(1), player.plays)
        assertEquals(listOf(0 to false), story.requests)
        tap()
        finishTurn(2)
    }

    @Test fun focusLossCancelsWaitingAutomaticTurn() {
        tap()
        finishTurn(1)
        story.defer = true
        player.complete()
        assertTrue(host.stillWaiting())
        controller.windowFocusChanged(false)
        assertTrue(story.cancellation!!.isDone)
        controller.windowFocusChanged(true)
        story.pending!!.invoke()
        time(3000)
        draw()
        assertEquals(1, host.reader.index)
        assertFalse(host.stillWaiting())
        assertEquals(listOf(1), player.plays)
    }

    @Test fun focusLossDuringFlipDoesNotStartSpeechOnReturn() {
        tap()
        finishTurn(1)
        player.complete()
        waitFor { view.flipping && host.reader.index == 2 }
        controller.windowFocusChanged(false)
        view.onWindowFocusChanged(false)
        controller.windowFocusChanged(true)
        time(2000)
        draw()
        assertFalse(view.flipping)
        assertFalse(player.busy)
        assertEquals(listOf(1), player.plays)
        assertEquals(2, host.reader.index)
        tap()
        finishTurn(3)
    }

    @Test fun wheelDuringFlipStopsAutoplayAtTheIncomingPage() {
        tap()
        finishTurn(1)
        player.complete()
        waitFor { view.flipping && host.reader.index == 2 }
        wheel()
        finishTurn(2)
        player.complete()
        time(3000)
        draw()
        assertEquals(2, host.reader.index)
        assertEquals(listOf(1, 2), player.plays)
    }

    @Test fun wheelDuringPendingAutomaticRequestBlocksLateTurn() = pendingWheel(KeyEvent.KEYCODE_VOLUME_UP)

    @Test fun reverseWheelDuringPendingAutomaticRequestBlocksLateTurn() = pendingWheel(KeyEvent.KEYCODE_VOLUME_DOWN)

    private fun pendingWheel(key: Int) {
        tap()
        finishTurn(1)
        story.defer = true
        player.complete()
        assertTrue(host.stillWaiting())
        wheel(key)
        assertTrue(story.cancellation!!.isDone)
        story.pending!!.invoke()
        time(3000)
        draw()
        assertEquals(1, host.reader.index)
        assertEquals(listOf(1), player.plays)
    }

    @Test fun slowTurnReturnsOutgoingCloudThenFlipsThenNarrates() {
        story.preview = false
        story.defer = true
        val before = frame.copy(Bitmap.Config.ARGB_8888, false)
        tap()
        assertTrue(host.stillWaiting())
        draw()
        time(600)
        draw()
        assertFalse(before.sameAs(frame))
        assertEquals(0, host.reader.index)
        assertFalse(view.flipping)
        assertFalse(player.busy)
        story.pending!!.invoke()
        loop.idle()
        time(900)
        waitFor { host.reader.index == 1 && host.reader.ready }
        assertTrue(view.revealing)
        assertFalse(view.flipping)
        assertFalse(player.busy)
        draw()
        time(400)
        draw()
        assertFalse(view.flipping)
        assertFalse(player.busy)
        time(150)
        draw()
        time(80)
        draw()
        assertTrue("before release revealing=${view.revealing}, flipping=${view.flipping}, now=${SystemClock.uptimeMillis()}", view.flipping)
        assertFalse(player.busy)
        finishTurn(1)
        before.recycle()
    }

    private fun touch(action: Int, x: Float, y: Float, down: Long = SystemClock.uptimeMillis()) {
        val e = MotionEvent.obtain(down, SystemClock.uptimeMillis(), action, x, y, 0)
        try {
            assertTrue(view.onTouchEvent(e))
        } finally {
            e.recycle()
        }
        loop.idle()
    }

    @Test fun endOfSetAwaitsFreshTapAcrossTwoSets() {
        tap()
        for (slot in 1..7) {
            finishTurn(slot)
            if (slot == 7) touch(MotionEvent.ACTION_DOWN, 310f, 582f)
            player.complete()
        }
        draw()
        touch(MotionEvent.ACTION_UP, 310f, 582f)
        assertTrue(view.awaitingContinuation)
        assertEquals("Keep going", view.contentDescription)
        assertEquals("android.widget.Button", view.accessibilityClassName)
        assertTrue(view.isClickable)
        assertFalse(host.stillWaiting())
        val original = frame.copy(Bitmap.Config.ARGB_8888, false)
        time(30000)
        draw()
        assertTrue(original.sameAs(frame))
        original.recycle()
        touch(MotionEvent.ACTION_DOWN, 240f, 550f)
        touch(MotionEvent.ACTION_MOVE, 50f, 445f)
        touch(MotionEvent.ACTION_UP, 50f, 445f)
        assertEquals(7, host.reader.index)
        assertEquals(7, story.requests.size)
        assertEquals(8, story.visits.size)
        touch(MotionEvent.ACTION_DOWN, 4f, 3f)
        draw()
        assertTrue(view.isPressed)
        touch(MotionEvent.ACTION_UP, 4f, 3f)
        tap()
        time(50)
        assertEquals(7 to false, story.requests.last())
        assertFalse(view.awaitingContinuation)
        for (slot in 8..15) {
            finishTurn(slot)
            player.complete()
        }
        draw()
        assertEquals(15, host.reader.index)
        assertTrue(view.awaitingContinuation)
        assertEquals(15, story.requests.size)
        assertEquals(16, story.visits.size)
        assertFalse(player.busy)
        assertNotNull(host.pendingSideTap())
        host.pendingSideTap()!!.invoke()
        time(50)
        loop.idle()
        finishTurn(16)
        assertEquals(15 to false, story.requests.last())
        assertFalse(view.awaitingContinuation)
    }
}
