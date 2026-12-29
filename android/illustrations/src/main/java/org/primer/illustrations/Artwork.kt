package org.primer.illustrations

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.Shader
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import kotlin.math.max
import kotlin.math.roundToInt

private fun Bitmap.jpeg() = ByteArrayOutputStream().use {
    check(compress(Bitmap.CompressFormat.JPEG, 90, it))
    it.toByteArray()
}

fun normalize(bytes: ByteArray, progress: (String) -> Unit = {}): ByteArray {
    require(bytes.size in 1..8 * 1024 * 1024)
    progress("header")
    val source = ImageDecoder.createSource(ByteBuffer.wrap(bytes))
    val bitmap = ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
        val (w, h) = info.size.run { width to height }
        val type = when (info.mimeType) {
            "image/jpeg" -> "jpeg"
            "image/png" -> "png"
            "image/webp" -> "webp"
            "image/avif" -> "avif"
            else -> "unknown"
        }
        progress("$type-${w}x$h")
        require(!info.isAnimated && type != "unknown")
        require(w in 320..4096 && h in 320..4096 && w * h <= 12_000_000)
        require(w.toDouble() / h in 0.45..1.6)
        val scale = max(480.0 / w, 640.0 / h)
        decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
        decoder.setTargetSize((w * scale).roundToInt(), (h * scale).roundToInt())
    }
    // Both bitmaps are private software surfaces. In a ten-page refill, release
    // their native storage as soon as the JPEG is ready, even on an encode error.
    try {
        progress("crop")
        val page = Bitmap.createBitmap(480, 640, Bitmap.Config.ARGB_8888)
        try {
            Canvas(page).apply {
                drawColor(Color.WHITE)
                drawBitmap(bitmap, ((480 - bitmap.width) / 2).toFloat(), ((640 - bitmap.height) / 2).toFloat(), null)
            }
            return page.jpeg()
        } finally {
            page.recycle()
        }
    } finally {
        bitmap.recycle()
    }
}

internal fun splitSheet(bytes: ByteArray, layout: SheetLayout): List<ByteArray> {
    require(bytes.size in 1..MAX_IMAGE)
    val source = ImageDecoder.createSource(ByteBuffer.wrap(bytes))
    val sheet = ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
        require(!info.isAnimated && info.mimeType in setOf("image/jpeg", "image/png", "image/webp", "image/avif"))
        layout.checkDimensions(info.size.width, info.size.height)
        decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
    }
    try {
        val page = Bitmap.createBitmap(480, 640, Bitmap.Config.ARGB_8888)
        try {
            val canvas = Canvas(page)
            val target = Rect(0, 0, page.width, page.height)
            val paint = Paint(Paint.FILTER_BITMAP_FLAG)
            return List(layout.cells) { index ->
                val crop = layout.crop(index, sheet.width, sheet.height)
                val rect = Rect(crop.left, crop.top, crop.right, crop.bottom)
                canvas.drawColor(Color.WHITE)
                canvas.drawBitmap(sheet, rect, target, paint)
                page.jpeg().also(::validate)
            }
        } finally {
            page.recycle()
        }
    } finally {
        sheet.recycle()
    }
}

// An original local illustration for every spread. Available while offline or waiting on a paid image.
fun illustrate(index: Int): ByteArray {
    val page = Bitmap.createBitmap(480, 640, Bitmap.Config.ARGB_8888)
    val c = Canvas(page)
    val p = Paint(Paint.ANTI_ALIAS_FLAG)
    fun oval(x: Int, y: Int, w: Int, h: Int, color: Int) {
        p.color = color or Color.BLACK
        c.drawOval((x-w).toFloat(), (y-h).toFloat(), (x+w).toFloat(), (y+h).toFloat(), p)
    }
    val gold = 0xffdc80
    val cream = 0xfff2db
    val coral = 0xf16d59
    val ink = 0x232244
    p.shader = LinearGradient(0f, 0f, 0f, 430f, 0xff22214e.toInt(), 0xffbd8391.toInt(), Shader.TileMode.CLAMP)
    c.drawPaint(p)
    p.shader = null
    repeat(38) {
        val x = (it * 73 + index * 29) % 480
        val y = (it * it * 17) % 290
        oval(x, y, 2, 4, cream)
        oval(x, y, 4, 1, cream)
    }
    if (index >= 4) oval(348, 132, 72, 72, gold)
    oval(445, 490, 380, 235, 0x30616b)
    oval(25, 498, 380, 191, 0x44837e)
    oval(275, 630, 495, 240, 0x184652)
    if (index == 5) {
        oval(416, 392, 110, 110, 0x214444)
        oval(401, 391, 60, 79, gold)
        oval(406, 400, 51, 69, 0xb05443)
        oval(382, 387, 8, 8, cream)
    }
    repeat(18) {
        val x = (it * 137 + 27) % 480
        val y = (it * 83) % 188 + 435
        oval(x, y, 5, 11, if (it % 3 == 0) coral else 0x5a9982)
    }
    if (index <= 1) {
        oval(275, 509, 180, 53, 0x6ba8b3)
        oval(307, 506, 60, 32, gold)
        oval(270, 508, 70, 2, 0x6ba8b3)
    }
    c.save()
    c.translate(if (index == 5) 200f else 160f, if (index == 3) 314f else 396f)
    oval(-61, 28, 24, 23, cream)
    oval(0, 0, 59, 75, cream)
    oval(33, 58, 47, 17, cream)
    c.save()
    c.rotate(when (index) { 0, 1, 2 -> 20f; 4 -> -28f; else -> -10f }, 0f, -80f)
    for (x in listOf(-24, 16)) {
        oval(x, -159, 17, 68, cream)
        oval(x, -165, 8, 46, 0xf2b4a2)
    }
    oval(15, -87, 70, 60, cream)
    oval(51, -97, 6, 8, ink)
    oval(82, -82, 6, 5, ink)
    oval(27, -74, 12, 7, 0xf2b4a2)
    c.restore()
    oval(4, -38, 62, 15, coral)
    c.rotate(14f)
    oval(-74, -22, 59, 11, coral)
    c.restore()
    if (index in 1..3) {
        val y = if (index == 3) 291 else 373
        oval(230, y, 23, 22, 0x6fa9df)
        oval(277, y, 48, 42, 0x6fa9df)
        oval(277, y-25, 48, 15, 0x294679)
        if (index == 2) oval(277, y-25, 26, 11, gold)
        if (index == 3) repeat(5) { oval(338 + it*17, 245 + it*it*7, 6, 11, 0xa9dbea) }
    }
    return page.jpeg()
}
