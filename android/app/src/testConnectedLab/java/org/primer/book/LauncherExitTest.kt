package org.primer.book

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Test

class LauncherExitTest {
    private val launcher = LauncherTarget("com.android.launcher3", "Home", exported = true, enabled = true)

    @Test fun requireExactlyOneEnabledExportedSystemLauncherMatch() {
        assertSame(launcher, systemLauncher(listOf(launcher)))
        assertNull(systemLauncher(emptyList()))
        assertNull(systemLauncher(listOf(launcher.copy(enabled = false))))
        assertNull(systemLauncher(listOf(launcher.copy(exported = false))))
        assertNull(systemLauncher(listOf(launcher.copy(packageName = "other.home"))))
        assertNull(systemLauncher(listOf(launcher, launcher.copy(name = "OtherHome"))))
        assertNull(systemLauncher(listOf(launcher, launcher.copy(enabled = false))))
    }

    @Test fun dismissalAndTimeoutShareOneLaunchAttempt() {
        var launches = 0
        val handoff = LauncherHandoff({ launches++ }, { error("Unexpected failure") })
        handoff.complete(active = false)
        assertEquals(0, launches)
        repeat(3) { handoff.complete(active = true) }
        assertEquals(1, launches)
    }

    @Test fun failedLaunchRestoresReaderOnceEvenIfAnotherCallbackArrives() {
        var launches = 0
        var failures = 0
        val handoff = LauncherHandoff({
            launches++
            throw SecurityException()
        }, { failures++ })
        repeat(3) { handoff.complete(active = true) }
        assertEquals(1, launches)
        assertEquals(1, failures)
    }

    @Test fun implicitHomeOnlyWhenPrimerResolves() {
        val reader = "org.primer.book"
        var launches = 0
        for (resolved in listOf(null, "android", launcher.packageName)) {
            returnToPrimer(resolved, reader) { launches++ }
        }
        assertEquals(0, launches)
        returnToPrimer(reader, reader) { launches++ }
        assertEquals(1, launches)
    }
}
