package primer.virtual

import java.io.File
import java.io.RandomAccessFile
import java.nio.file.Files
import javax.imageio.ImageIO
import org.junit.Assert.*
import org.junit.Test
import primer.Event
import primer.Mode

class SessionTest {
    private val root = File(System.getProperty("primer.root"))
    private val demo = root.resolve("fixtures/packs/demo.primer")
    private val key = root.resolve("contracts/TEST.der")
    private val out = root.resolve(".local/evidence").apply { mkdirs() }

    @Test fun wholeBookAndTwentyWorkerDeaths() {
        var time = 0L
        Session(demo, key) { time }.use { session ->
            assertEquals(Mode.PAGE, session.reader.mode)
            assertEquals(100, session.reader.count)
            ImageIO.write(session.frame(), "png", out.resolve("virtual-start.png"))
            for (i in 0..99) {
                val shown = session.frame()
                assertEquals(i, session.reader.index)
                assertEquals(480, shown.width)
                assertEquals(640, shown.height)
                assertTrue(session.reader.ready)
                if (i % 5 == 0) {
                    session.worker.killForTest()
                    assertSame(shown, session.frame())
                    assertEquals(i, session.reader.index)
                }
                time += 110
                assertTrue(session.dispatch(Event.Tap))
                assertFalse(session.dispatch(Event.Tap))
            }
            assertEquals(21, session.worker.launches)
            assertEquals(Mode.END, session.reader.mode)
            ImageIO.write(session.frame(), "png", out.resolve("virtual-end.png"))
            repeat(1000) {
                time += 120
                assertFalse(session.dispatch(Event.WheelNext))
            }
            assertEquals(100, session.reader.index)
            assertTrue(session.dispatch(Event.WheelPrevious))
            assertEquals(99, session.reader.index)
            val prior = session.frame()
            repeat(100) {
                assertTrue(session.dispatch(Event.SleepRequested))
                time += 120
                assertFalse(session.dispatch(Event.Tap))
                assertTrue(session.dispatch(Event.Wake))
                assertSame(prior, session.frame())
            }
            assertEquals(21, session.worker.launches)
        }
    }

    @Test fun rejectBadMediaBeforeShowingAnyPage() {
        val bad = root.resolve("contracts/vectors").listFiles()!!.filter {
            it.extension == "primer" && it.name !in setOf("positive.primer", "initial.primer")
        }
        assertTrue(bad.size >= 45)
        for (file in bad) Session(file, key).use {
            assertEquals(file.name, Mode.FALLBACK, it.reader.mode)
            assertFalse(it.dispatch(Event.Tap))
        }
    }

    @Test fun restoreLastCompletePositionOrStartSafely() {
        val folder = Files.createTempDirectory("bookmarks").toFile()
        val file = folder.resolve("position")
        val bookmark = Bookmark(file)
        try {
            Session(demo, key, bookmark).use { assertTrue(it.dispatch(Event.Tap)) }
            Session(demo, key, bookmark).use { assertEquals(1, it.reader.index) }
            file.writeText(file.readText().substringBeforeLast('/') + "/101")
            Session(demo, key, bookmark).use { assertEquals(0, it.reader.index) }
            file.writeText("other/1/68")
            Session(demo, key, bookmark).use { assertEquals(0, it.reader.index) }
        } finally { folder.deleteRecursively() }
    }

    @Test fun tamperDuringUseReplacesFrameWithFallback() {
        val file = Files.createTempFile("virtual", ".primer").toFile()
        try {
            demo.copyTo(file, overwrite = true)
            Session(file, key).use {
                assertEquals(Mode.PAGE, it.reader.mode)
                RandomAccessFile(file, "rw").use { target -> target.setLength(10) }
                assertTrue(it.dispatch(Event.WheelNext))
                assertEquals(Mode.FALLBACK, it.reader.mode)
                assertFalse(it.dispatch(Event.WheelPrevious))
                assertEquals(fallback().getRGB(240, 320), it.frame().getRGB(240, 320))
            }
        } finally { file.delete() }
    }
}
