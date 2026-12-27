package org.primer.illustrations

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Shader
import java.io.ByteArrayOutputStream
import kotlin.random.Random

/** Moss spots a bubble. All coordinates are in page pixels. */
fun dinosaurSeed(): ByteArray {
    val page = Bitmap.createBitmap(480, 640, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(page)
    val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { strokeCap = Paint.Cap.ROUND }
    val random = Random(71)
    val cream = 0xfff4cf
    val gold = 0xffbd36
    val teal = 0x278c80
    val shade = 0x17675f
    val ink = 0x193f43

    fun oval(x: Int, y: Int, rx: Int, ry: Int, color: Int) {
        paint.color = color or Color.BLACK
        canvas.drawOval((x-rx).toFloat(), (y-ry).toFloat(), (x+rx).toFloat(), (y+ry).toFloat(), paint)
    }

    fun shape(color: Int, x: Int, y: Int, draw: Path.() -> Unit) {
        val path = Path().apply {
            moveTo(x.toFloat(), y.toFloat())
            draw()
        }
        paint.color = color or Color.BLACK
        canvas.drawPath(path, paint)
    }

    fun arc(x: Int, y: Int, radius: Int, start: Int, sweep: Int, width: Int, color: Int) {
        paint.style = Paint.Style.STROKE
        paint.strokeWidth = width.toFloat()
        paint.color = color or Color.BLACK
        canvas.drawArc((x-radius).toFloat(), (y-radius).toFloat(), (x+radius).toFloat(),
            (y+radius).toFloat(), start.toFloat(), sweep.toFloat(), false, paint)
        paint.style = Paint.Style.FILL
    }

    paint.shader = LinearGradient(0f, 0f, 0f, 390f, 0xfffed99c.toInt(), 0xfffff6d9.toInt(), Shader.TileMode.CLAMP)
    canvas.drawPaint(paint)
    paint.shader = null
    oval(92, 106, 66, 66, 0xffe888)
    oval(92, 106, 53, 53, gold)
    for (x in listOf(0, 420)) {
        oval(x, 220, 90, 16, 0xfff9eb)
        oval(x + 18, 209, 34, 25, 0xfff9eb)
        oval(x - 17, 199, 33, 37, 0xfff9eb)
    }
    oval(417, 456, 271, 159, 0xc5d899)
    oval(46, 480, 278, 187, 0x9ebc78)
    oval(272, 580, 383, 191, 0xe4d879)
    oval(103, 727, 440, 240, 0xb5c866)
    oval(238, 543, 166, 19, 0x869e56)

    // Tail, far feet and a scalloped ridge of plates.
    shape(shade, 174, 449) {
        cubicTo(89f, 468f, 54f, 421f, 33f, 398f)
        cubicTo(15f, 382f, 22f, 468f, 96f, 493f)
        quadTo(155f, 515f, 184f, 494f)
    }
    for (x in listOf(196, 313)) {
        oval(x, 506, 29, 41, shade)
        oval(x + 8, 531, 34, 17, shade)
    }
    for ((x, y) in listOf(91 to 435, 134 to 407, 184 to 378, 236 to 349, 255 to 303, 270 to 262)) {
        canvas.save()
        canvas.rotate(-34f, x.toFloat(), y.toFloat())
        shape(gold, x - 28, y + 27) {
            quadTo(x.toFloat(), (y-68).toFloat(), (x+28).toFloat(), (y+27).toFloat())
        }
        canvas.restore()
    }
    shape(teal, 97, 462) {
        cubicTo(130f, 367f, 245f, 424f, 257f, 307f)
        cubicTo(261f, 217f, 372f, 213f, 384f, 281f)
        cubicTo(461f, 278f, 448f, 371f, 349f, 365f)
        cubicTo(340f, 489f, 308f, 529f, 204f, 519f)
        quadTo(124f, 512f, 97f, 462f)
    }
    shape(cream, 349, 365) {
        cubicTo(342f, 477f, 310f, 527f, 213f, 519f)
        cubicTo(292f, 498f, 310f, 448f, 314f, 359f)
        quadTo(329f, 365f, 349f, 365f)
    }
    for (x in listOf(154, 267)) {
        oval(x, 495, 33, 52, teal)
        oval(x + 8, 532, 37, 18, teal)
        for (toe in 0..2) oval(x + 19 + toe * 9, 543, 4, 6, cream)
    }
    oval(169, 432, 16, 11, 0x70bda0)
    oval(205, 421, 9, 7, 0x70bda0)
    oval(190, 456, 7, 6, 0x70bda0)
    oval(302, 330, 22, 13, 0xff9980)
    oval(322, 292, 16, 21, ink)
    oval(328, 283, 6, 6, Color.WHITE)
    oval(313, 300, 3, 3, cream)
    oval(405, 306, 5, 6, shade)
    arc(366, 313, 24, 42, 90, 5, ink)

    // A translucent soap bubble with a reflected crescent.
    oval(362, 135, 65, 65, 0x68b8db)
    oval(362, 135, 60, 60, 0xa0dce8)
    arc(362, 135, 51, 19, 99, 9, 0x72bedd)
    arc(362, 135, 51, 185, 65, 8, Color.WHITE)
    oval(355, 84, 5, 5, Color.WHITE)
    oval(393, 161, 8, 8, cream)
    for ((x, y) in listOf(270 to 99, 447 to 175, 242 to 181)) {
        oval(x, y, 4, 13, Color.WHITE)
        oval(x, y, 10, 4, Color.WHITE)
    }

    for ((x, y) in listOf(46 to 510, 414 to 453, 380 to 555, 109 to 590, 316 to 609)) {
        oval(x, y + 21, 3, 23, 0x568858)
        oval(x - 8, y + 26, 10, 5, 0x568858)
        oval(x + 8, y + 31, 10, 5, 0x568858)
        repeat(5) {
            oval(x, y - 11, 8, 11, if (x > 370) cream else 0xff835c)
            canvas.rotate(72f, x.toFloat(), y.toFloat())
        }
        oval(x, y, 8, 8, gold)
    }

    // Fine paper grain, seeded independently of the clock.
    val pixels = IntArray(480 * 640)
    page.getPixels(pixels, 0, 480, 0, 0, 480, 640)
    for (i in pixels.indices) {
        val color = pixels[i]
        val grain = random.nextInt(-7, 8)
        pixels[i] = Color.rgb(
            (Color.red(color) + grain).coerceIn(0, 255),
            (Color.green(color) + grain).coerceIn(0, 255),
            (Color.blue(color) + grain).coerceIn(0, 255)
        )
    }
    page.setPixels(pixels, 0, 480, 0, 0, 480, 640)
    return ByteArrayOutputStream().use {
        check(page.compress(Bitmap.CompressFormat.JPEG, 90, it))
        it.toByteArray()
    }
}
