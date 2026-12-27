package primer

import org.junit.Assert.assertEquals
import org.junit.Test

class RecoveryBudgetTest {
    @Test fun threeLaunchesPerWindow() {
        for (count in 0..2) {
            assertEquals(0L, RecoveryBudget.retryAfterMs(true, 100L, count, 100L))
        }
        assertEquals(60_000L, RecoveryBudget.retryAfterMs(true, 100L, 3, 100L))
        assertEquals(1L, RecoveryBudget.retryAfterMs(true, 100L, 3, 60_099L))
        assertEquals(0L, RecoveryBudget.retryAfterMs(true, 100L, 3, 60_100L))
        assertEquals(0L, RecoveryBudget.retryAfterMs(true, 100L, 3, 60_101L))
    }

    @Test fun rebootResetsBudget() {
        assertEquals(0L, RecoveryBudget.retryAfterMs(false, 90_000L, 3, 1L))
    }

    @Test fun malformedRecordsAndClockExtremes() {
        assertEquals(60_000L, RecoveryBudget.retryAfterMs(true, Long.MIN_VALUE, 3, Long.MAX_VALUE))
        assertEquals(60_000L, RecoveryBudget.retryAfterMs(true, 2L, 1, 1L))
        assertEquals(60_000L, RecoveryBudget.retryAfterMs(true, 0L, -1, 1L))
        assertEquals(60_000L, RecoveryBudget.retryAfterMs(true, 0L, 4, 1L))
        assertEquals(1L, RecoveryBudget.retryAfterMs(true, Long.MAX_VALUE - 59_999L, 3, Long.MAX_VALUE))
        assertEquals(0L, RecoveryBudget.retryAfterMs(true, 0L, 3, Long.MAX_VALUE))
    }
}
