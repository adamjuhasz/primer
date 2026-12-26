package primer.virtual

import java.awt.Color
import java.awt.Font
import java.awt.Graphics2D
import java.awt.RenderingHints
import java.awt.image.BufferedImage

private val sky = Color(0x182642)

private fun scene(draw: Graphics2D.() -> Unit): BufferedImage {
    val image = BufferedImage(480, 640, BufferedImage.TYPE_INT_RGB)
    val graphics = image.createGraphics()
    try {
        graphics.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
        graphics.color = sky
        graphics.fillRect(0, 0, image.width, image.height)
        graphics.draw()
    } finally {
        graphics.dispose()
    }
    return image
}

private fun Graphics2D.disc(x: Int, y: Int, radius: Int, fill: Color) {
    color = fill
    fillOval(x - radius, y - radius, radius * 2, radius * 2)
}

fun fallback(): BufferedImage = scene {
    disc(240, 320, 21, Color(0x849cb4))
}

fun ending(): BufferedImage = scene {
    val gold = Color(0xffdfa0)
    for (i in 1..29) {
        disc(i * 137 % 480, i * i * 17 % 353 + 12, i % 3 + 1, gold)
    }
    disc(240, 226, 79, gold)
    disc(275, 194, 72, sky)
    disc(355, 888, 498, Color(0x315a67))
    disc(32, 930, 482, Color(0x244654))
    disc(385, 1100, 570, Color(0x112e40))
    color = gold
    font = Font(Font.SERIF, Font.PLAIN, 34)
    val title = "The end"
    drawString(title, 240 - fontMetrics.stringWidth(title) / 2, 467)
}
