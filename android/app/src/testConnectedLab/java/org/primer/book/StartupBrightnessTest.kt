package org.primer.book

import org.junit.Assert.*
import org.junit.Test

class StartupBrightnessTest {
    @Test fun newBootUsesFullBrightnessAndReopeningKeepsTheManualSetting() {
        var saved = -1
        val writes = mutableListOf<Pair<String, Int>>()
        fun open(boot: Int) = setBootDefault(boot, saved, { key, value -> writes.add(key to value) }) {
            saved = boot
        }
        val expected = listOf("screen_brightness_mode" to 0, "screen_brightness" to 255)
        open(10)
        assertEquals(expected, writes)
        writes.clear()
        open(10)
        assertTrue(writes.isEmpty())
        open(11)
        assertEquals(expected, writes)
        assertEquals(11, saved)
    }

    @Test fun unreadableBootDoesNotOverwriteTheSlider() {
        setBootDefault(-1, 2, { _, _ -> fail() }, { fail() })
    }

    @Test fun failedWriteDoesNotRecordSuccess() {
        var saved = 2
        assertThrows(SecurityException::class.java) {
            setBootDefault(3, saved, { _, value -> if (value == 255) throw SecurityException() }) { saved = 3 }
        }
        assertEquals(2, saved)
    }
}
