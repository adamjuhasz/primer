package primer

import org.junit.Assert.*
import org.junit.Test

class ExitGestureTest {
    private val swipe = ExitGesture()
    private fun reveal() {
        swipe.down(0, 55f, 180f, 0)
        swipe.move(0, 200f, 235f, 100)
        swipe.move(0, 191f, 247f, 120)
        assertFalse(swipe.up(0, 420f, 332f, 420))
        assertTrue(swipe.visible)
    }

    @Test fun separatedHumanStrokes() {
        reveal()
        swipe.down(1, 111f, 522f, 500)
        swipe.move(1, 290f, 563f, 660)
        assertTrue(swipe.progress in .5f.. .7f)
        assertTrue(swipe.up(1, 390f, 480f, 940))
        assertFalse(swipe.visible)
        assertFalse(swipe.up(1, 390f, 480f, 950))
    }

    @Test fun partialDragSpringsBackAndCanRetry() {
        reveal()
        swipe.down(0, 90f, 510f, 500)
        swipe.move(0, 395f, 510f, 800)
        assertFalse(swipe.up(0, 235f, 510f, 950))
        assertEquals(0f, swipe.progress)
        assertTrue(swipe.visible)
        swipe.down(0, 90f, 510f, 990)
        assertTrue(swipe.up(0, 366f, 570f, 1300))
    }

    @Test fun rejectShortWrongWayAndVertical() {
        for ((start, end, y) in listOf(Triple(40f, 330f, 300f), Triple(395f, 30f, 300f),
            Triple(45f, 450f, 600f), Triple(150f, 470f, 300f))) {
            swipe.down(0, start, 300f, 0)
            assertFalse(swipe.up(0, end, y, 550))
            assertFalse(swipe.visible)
        }
    }

    @Test fun rejectTimeoutWrongStartAndInterruptedTouches() {
        for (failure in listOf("expired", "cancel", "mismatch", "outside", "drift")) {
            reveal()
            swipe.down(0, if (failure == "outside") 205f else 95f, 510f, 500)
            if (failure == "cancel") swipe.cancel()
            if (failure == "drift") swipe.move(0, 275f, 345f, 650)
            assertFalse(swipe.up(if (failure == "mismatch") 1 else 0, 392f, 520f,
                if (failure == "expired") 8420 else 900))
            assertFalse(swipe.visible)
        }
    }
}
