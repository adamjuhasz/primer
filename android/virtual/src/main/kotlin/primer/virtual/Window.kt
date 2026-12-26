package primer.virtual

import java.awt.Color
import java.awt.Dimension
import java.awt.Graphics
import java.awt.Point
import java.awt.event.KeyAdapter
import java.awt.event.KeyEvent
import java.awt.event.MouseAdapter
import java.awt.event.MouseEvent
import java.awt.event.WindowAdapter
import java.awt.event.WindowEvent
import java.awt.image.BufferedImage
import java.util.concurrent.Executors
import javax.swing.JFrame
import javax.swing.JPanel
import javax.swing.SwingUtilities
import primer.Event

fun openWindow(session: Session) {
    SwingUtilities.invokeLater { BookWindow(session).open() }
}

private class BookWindow(private val session: Session) : JPanel() {
    private val window = JFrame("PrimerOS · Desktop preview")
    private val worker = Executors.newSingleThreadExecutor()
    private var image: BufferedImage? = null
    private var asleep = false
    private var pressed: Point? = null
    private var spaceHeld = false
    private var closing = false
    private var busy = false
    private var pending: Event? = null

    fun open() {
        background = Color.BLACK
        preferredSize = Dimension(480, 640)
        isFocusable = true
        window.contentPane = this
        window.defaultCloseOperation = JFrame.DO_NOTHING_ON_CLOSE
        window.addWindowListener(object : WindowAdapter() {
            override fun windowClosing(event: WindowEvent) = close()
        })
        window.addWindowFocusListener(object : WindowAdapter() {
            override fun windowLostFocus(event: WindowEvent) {
                pressed = null
                spaceHeld = false
            }
        })
        val mouse = object : MouseAdapter() {
            override fun mousePressed(event: MouseEvent) {
                pressed = event.point.takeIf { SwingUtilities.isLeftMouseButton(event) && inside(it) }
            }

            override fun mouseDragged(event: MouseEvent) {
                if ((pressed?.distance(event.point) ?: 0.0) > 12.0) pressed = null
            }

            override fun mouseReleased(event: MouseEvent) {
                mouseDragged(event)
                val tap = pressed != null && inside(event.point) && SwingUtilities.isLeftMouseButton(event)
                pressed = null
                if (tap) submit(Event.Tap)
            }
        }
        addMouseListener(mouse)
        addMouseMotionListener(mouse)
        addMouseWheelListener {
            when {
                it.wheelRotation < 0 -> submit(Event.WheelPrevious)
                it.wheelRotation > 0 -> submit(Event.WheelNext)
            }
        }
        addKeyListener(object : KeyAdapter() {
            override fun keyPressed(event: KeyEvent) {
                when (event.keyCode) {
                    KeyEvent.VK_LEFT, KeyEvent.VK_UP -> submit(Event.WheelPrevious)
                    KeyEvent.VK_RIGHT, KeyEvent.VK_DOWN -> submit(Event.WheelNext)
                    KeyEvent.VK_SPACE -> if (!spaceHeld) {
                        spaceHeld = true
                        submit(if (asleep) Event.Wake else Event.SleepRequested)
                    }
                }
            }

            override fun keyReleased(event: KeyEvent) {
                if (event.keyCode == KeyEvent.VK_SPACE) spaceHeld = false
            }
        })
        window.pack()
        window.setLocationRelativeTo(null)
        window.isVisible = true
        requestFocusInWindow()
        load(null)
    }

    private fun inside(point: Point): Boolean =
        point.x - (width - 480) / 2 in 0 until 480 && point.y - (height - 640) / 2 in 0 until 640

    override fun paintComponent(graphics: Graphics) {
        super.paintComponent(graphics)
        if (!asleep) image?.let {
            graphics.drawImage(it, (width - 480) / 2, (height - 640) / 2, null)
        }
    }

    // The EDT owns the pending slot. Navigation cannot displace a sleep or wake request.
    private fun submit(event: Event) {
        if (closing) return
        if (!busy) load(event)
        else if (pending != Event.SleepRequested && pending != Event.Wake) pending = event
    }

    private class Frame(val image: BufferedImage?)

    private fun load(event: Event?) {
        busy = true
        worker.execute {
            val result = runCatching {
                if (event == null || session.dispatch(event)) {
                    Frame(if (event == Event.SleepRequested) null else session.frame())
                } else null
            }
            SwingUtilities.invokeLater {
                if (closing) return@invokeLater
                if (result.isFailure) {
                    // Keep the display surface present even if the book session fails.
                    pending = null
                    image = fallback()
                    asleep = false
                    repaint()
                    return@invokeLater
                }
                val next = result.getOrNull()
                if (next != null) {
                    image = next.image
                    asleep = image == null
                    repaint()
                }
                busy = false
                pending?.let {
                    pending = null
                    load(it)
                }
            }
        }
    }

    private fun close() {
        if (closing) return
        closing = true
        pending = null
        window.dispose()
        worker.execute { session.close() }
        worker.shutdown()
    }
}
