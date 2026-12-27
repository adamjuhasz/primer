package primer

import org.junit.Assert.*
import org.junit.Test

class SideClicksTest {
    private val keys = SideClicks()
    private fun press(down: Long, session: Long = 1) = keys.click(session, down, down + 50, down + 70)

    @Test fun threeShortClicksOnce() {
        assertFalse(press(100))
        assertFalse(press(230))
        assertTrue(press(380))
        assertFalse(press(490))
        assertFalse(press(600))
        assertFalse(press(710))
    }

    @Test fun focusLossSleepAndWakeDiscardTheSequence() {
        assertFalse(press(100))
        assertFalse(press(230))
        assertFalse(press(380, 340))
        assertFalse(press(510, -1))
        assertFalse(press(640, 660))
        assertFalse(press(730, 660))
        assertFalse(press(840, 660))
        assertTrue(press(970, 660))
    }

    @Test fun rejectHoldsLargeGapsDuplicatesAndStaleDelivery() {
        assertFalse(press(50))
        assertFalse(press(150))
        assertFalse(press(570))
        assertFalse(press(570))
        assertFalse(keys.click(1, 670, 1100, 1110))
        assertFalse(keys.click(1, 1200, 1220, 2050))
        assertFalse(press(2100))
        assertFalse(press(2200))
        assertFalse(keys.click(1, 2300, 2400, 2320))
    }
}
