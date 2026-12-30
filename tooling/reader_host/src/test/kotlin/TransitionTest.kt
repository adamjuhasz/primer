package org.primer.book

import android.animation.ValueAnimator
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.os.Bundle
import android.os.Looper
import android.view.ViewGroup
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import org.robolectric.shadows.ShadowChoreographer
import primer.Mode
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = Config.NONE, shadows = [FontResources::class],
    application = ReaderApp::class, qualifiers = "w480dp-h640dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class TransitionTest {
    private val loop get() = shadowOf(Looper.getMainLooper())
    private lateinit var controller: ActivityController<BookActivity>
    private val host get() = controller.get()
    private lateinit var view: PageView
    private lateinit var frame: Bitmap
    private lateinit var canvas: Canvas
    private val sounds = mutableListOf<String>()

    private fun page(color: Int) = Bitmap.createBitmap(480, 640, Bitmap.Config.ARGB_8888).apply {
        eraseColor(color)
    }

    @Before fun setup() {
        Edition.source = FakeStory()
        controller = Robolectric.buildActivity(BookActivity::class.java).create(Bundle()).start().resume().visible()
        controller.windowFocusChanged(true)
        view = host.findViewById<ViewGroup>(android.R.id.content).getChildAt(0) as PageView
        view.layout(0, 0, 480, 640)
        frame = page(Color.BLACK)
        canvas = Canvas(frame)
        repeat(1000) {
            loop.idle()
            if (host.activeReader() && host.cachedBytes >= 2 * 480 * 640 * 4) {
                ShadowChoreographer.setPaused(true)
                ShadowChoreographer.setFrameDelay(Duration.ofMillis(16))
                view.show(page(Color.RED), Mode.PAGE)
                view.sound = object : GenerationSound {
                    override fun waitCue() = Unit
                    override fun start() { sounds += "start" }
                    override fun fadeOut() { sounds += "fade" }
                    override fun stop() { sounds += "stop" }
                    override fun release() = Unit
                }
                draw()
                return
            }
            Thread.sleep(3)
        }
        fail("Initial decode timed out")
    }

    @After fun teardown() {
        if (::controller.isInitialized) controller.pause().stop().destroy()
        if (::frame.isInitialized) frame.recycle()
    }

    private fun draw() {
        view.draw(canvas)
        loop.idle()
    }

    private fun time(ms: Long) = loop.idleFor(Duration.ofMillis(ms))

    @Test fun coverWaitsForPageBeforeStartingItsClock() {
        val cover = BookOpening(page(Color.BLUE))
        assertTrue(cover.draw(canvas, null, 20))
        assertTrue(cover.draw(canvas, null, 3000))
        val image = page(Color.RED)
        assertTrue(cover.draw(canvas, image, 4000))
        assertEquals(Color.BLUE, frame.getPixel(240, 320))
        assertTrue(cover.draw(canvas, image, 4419))
        assertEquals(Color.RED, frame.getPixel(100, 320))
        assertFalse(cover.draw(canvas, image, 4420))
    }

    @Test fun shortWaitSkipsReturnButFullWaitSettlesWithoutTear() {
        view.setWaiting(true)
        draw()
        time(429)
        view.show(page(Color.BLUE), Mode.PAGE, animateArrival = true)
        assertFalse(view.revealing)
        draw()
        assertEquals(Color.BLUE, frame.getPixel(240, 320))
        view.setWaiting(true)
        draw()
        time(430)
        view.show(page(Color.RED), Mode.PAGE, animateArrival = true)
        assertTrue(view.revealing)
        assertFalse(view.flipping)
        val draws = host.draws
        draw()
        time(540)
        draw()
        assertEquals(draws, host.draws)
        assertTrue(view.revealing)
        time(60)
        draw()
        assertFalse(view.revealing)
        assertEquals(Color.RED, frame.getPixel(240, 320))
        assertEquals(listOf("start", "fade", "start", "fade"), sounds)
    }

    @Test fun redrawsAndRepeatedStopsDoNotDuplicatePhaseSignals() {
        view.setWaiting(true)
        repeat(3) { draw() }
        time(600)
        assertTrue(view.showFlip(page(Color.BLUE)))
        repeat(3) { draw() }
        time(600)
        assertTrue(view.flipping)
        repeat(3) { draw() }
        view.finishReveal()
        view.finishReveal()
        repeat(3) { draw() }
        val phases = (host.application as ReaderApp).diagnostics.snapshot()
            .map { it.substringAfterLast(':') }
            .filter { it in setOf("OPENING", "SWIRL", "SETTLE", "TEAR", "IDLE") }
        assertEquals(listOf("SWIRL", "SETTLE", "TEAR", "IDLE"), phases)
    }

    @Test fun returnMustFitEntirelyWithinWaitBudget() {
        view.setWaiting(true)
        draw()
        time(23_941)
        assertTrue(view.showFlip(page(Color.BLUE)))
        assertTrue(view.flipping)
        view.finishReveal()
        view.setWaiting(true)
        draw()
        time(23_940)
        assertTrue(view.showFlip(page(Color.GREEN)))
        assertTrue(view.revealing)
        assertFalse(view.flipping)
        draw()
        time(560)
        assertTrue(view.flipping)
        assertEquals(listOf("start", "fade", "start", "fade"), sounds)
    }

    @Test fun budgetExpiresWithoutEndingTheRequestOrStartingAnIdleLoop() {
        val story = Edition.source
        story.preview = false
        story.defer = true
        view.performClick()
        draw()
        time(24_499)
        assertEquals(listOf("start"), sounds)
        time(1)
        assertEquals(listOf("start", "fade"), sounds)
        assertTrue(host.stillWaiting())
        draw()
        val draws = host.draws
        time(30_000)
        assertEquals(draws, host.draws)
        assertTrue(host.stillWaiting())
        assertFalse(story.cancellation!!.isDone)
    }

    @Test fun interruptionDuringReturnKeepsIncomingPageAndCancelsPendingTear() {
        view.setWaiting(true)
        draw()
        time(600)
        assertTrue(view.showFlip(page(Color.BLUE)))
        draw()
        assertTrue(view.revealing)
        assertFalse(view.flipping)
        view.interruptEffects()
        time(700)
        draw()
        assertFalse(view.revealing)
        assertEquals(Color.BLUE, frame.getPixel(240, 320))
        assertEquals(listOf("start", "fade", "stop"), sounds)
    }

    @Test fun replacingReverseTearDiscardsOldCompletionAndTrimEndsReplacement() {
        assertTrue(view.showFlip(page(Color.BLUE), forward = false))
        draw()
        assertEquals(Color.RED, frame.getPixel(240, 320))
        time(600)
        assertTrue(view.showFlip(page(Color.GREEN)))
        draw()
        assertEquals(Color.BLUE, frame.getPixel(240, 320))
        time(500)
        assertTrue(view.flipping)
        host.onTrimMemory(android.content.ComponentCallbacks2.TRIM_MEMORY_UI_HIDDEN)
        assertFalse(view.revealing)
        time(1000)
        draw()
        assertEquals(Color.GREEN, frame.getPixel(240, 320))
    }

    @Test fun disabledAnimationsSkipCloudAndTear() {
        org.robolectric.util.ReflectionHelpers.setStaticField(ValueAnimator::class.java, "sDurationScale", 0f)
        try {
            view.setWaiting(true)
            val draws = host.draws
            draw()
            assertTrue(host.draws > draws)
            val next = page(Color.BLUE)
            assertFalse(view.showFlip(next))
            view.show(next, Mode.PAGE, animateArrival = true)
            draw()
            assertFalse(view.revealing)
            assertEquals(Color.BLUE, frame.getPixel(240, 320))
            assertEquals(listOf("start", "fade"), sounds)
        } finally {
            org.robolectric.util.ReflectionHelpers.setStaticField(ValueAnimator::class.java, "sDurationScale", 1f)
        }
    }
}
