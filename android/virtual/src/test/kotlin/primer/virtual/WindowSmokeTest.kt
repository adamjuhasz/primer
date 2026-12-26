package primer.virtual

import java.awt.Color
import java.awt.GraphicsEnvironment
import java.awt.KeyboardFocusManager
import java.awt.Window
import java.awt.event.KeyEvent
import java.awt.event.MouseEvent
import java.awt.event.MouseWheelEvent
import java.awt.event.WindowEvent
import java.awt.image.BufferedImage
import java.io.File
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit
import javax.swing.JFrame
import javax.swing.SwingUtilities
import org.junit.Test

class WindowSmokeTest {
    private fun <T> onUi(block: () -> T): T {
        val task = FutureTask(block)
        SwingUtilities.invokeLater(task)
        return task.get(5, TimeUnit.SECONDS)
    }

    private fun await(label: String, condition: () -> Boolean) {
        val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
        while (!condition()) {
            check(System.nanoTime() < deadline) { "Timed out waiting for $label" }
            Thread.sleep(25)
        }
    }

    @Test fun preview() {
        check(!GraphicsEnvironment.isHeadless())
        val root = File(System.getProperty("primer.root"))
        // Controlled detents beyond the reader debounce interval, independent of host speed.
        val clock = java.util.concurrent.atomic.AtomicLong()
        val session = Session(root.resolve("fixtures/packs/demo.primer"), root.resolve("contracts/TEST.der")) {
            clock.addAndGet(120)
        }
        check(session.reader.count == 100 && session.reader.ready)
        fun decoder() = ProcessHandle.current().children().use { children ->
            children.filter {
                it.info().arguments().orElse(emptyArray()).lastOrNull() == Decoder::class.java.name
            }.findFirst().orElse(null)
        }
        val original = checkNotNull(decoder())
        openWindow(session)
        val window = onUi { Window.getWindows().filterIsInstance<JFrame>().single() }
        val panel = window.contentPane
        fun paint(): IntArray = onUi {
            val image = BufferedImage(480, 640, BufferedImage.TYPE_INT_RGB)
            val graphics = image.createGraphics()
            try { panel.paint(graphics) } finally { graphics.dispose() }
            image.getRGB(0, 0, 480, 640, null, 0, 480)
        }
        fun scroll(rotation: Int) = onUi {
            panel.dispatchEvent(MouseWheelEvent(panel, MouseEvent.MOUSE_WHEEL, System.currentTimeMillis(),
                0, 240, 320, 0, false, MouseWheelEvent.WHEEL_UNIT_SCROLL, 1, rotation))
        }
        fun space() = onUi {
            for (id in listOf(KeyEvent.KEY_PRESSED, KeyEvent.KEY_RELEASED)) {
                val key = KeyEvent(panel, id, System.currentTimeMillis(), 0, KeyEvent.VK_SPACE, ' ')
                KeyboardFocusManager.getCurrentKeyboardFocusManager().redispatchEvent(panel, key)
            }
        }
        try {
            val first = session.frame().getRGB(0, 0, 480, 640, null, 0, 480)
            check(first.any { it != Color.BLACK.rgb })
            await("first page") { paint().contentEquals(first) }
            onUi {
                for (id in listOf(MouseEvent.MOUSE_PRESSED, MouseEvent.MOUSE_RELEASED)) {
                    panel.dispatchEvent(MouseEvent(panel, id, System.currentTimeMillis(), 0,
                        240, 320, 1, false, MouseEvent.BUTTON1))
                }
            }
            await("tap") { !paint().contentEquals(first) }
            val second = paint()
            session.worker.killForTest()
            check(!original.isAlive && paint().contentEquals(second))
            scroll(-1)
            await("previous page") { paint().contentEquals(first) }
            check(checkNotNull(decoder()).pid() != original.pid())
            scroll(1)
            await("next page") { paint().contentEquals(second) }
            space()
            await("sleep") { paint().all { it == Color.BLACK.rgb } }
            space()
            await("wake") { paint().contentEquals(second) }
        } finally {
            onUi { window.dispatchEvent(WindowEvent(window, WindowEvent.WINDOW_CLOSING)) }
            await("window disposal") { onUi { !window.isDisplayable } }
            await("decoder shutdown") { decoder() == null }
        }
    }
}
