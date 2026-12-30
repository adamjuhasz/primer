package org.primer.book

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader
import android.os.Build

/** A top-bound leaf with a curved paper underside and a soft shadow on the page beneath. */
internal class NotePageRenderer(private val allowShader: Boolean = true) {
    private val mesh = NotePage()
    private var shader: NotePageShader? = null
    private var failed = false
    internal val usingShader get() = shader != null

    fun release() {
        if (Build.VERSION.SDK_INT >= 33) shader?.release()
    }

    private val bitmap = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val fibers = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xfffff7e6.toInt() }
    private val seamShadow = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0x550e0d14 }
    private val shade = Paint(Paint.ANTI_ALIAS_FLAG)
    private val matrix = Matrix()
    private val band = Path()
    private val shadow = LinearGradient(0f, 0f, NotePage.NX, NotePage.NY,
        intArrayOf(0x96151220.toInt(), 0x53141220, 0x1c141220, 0x00141220),
        floatArrayOf(0f, .19f, .57f, 1f), Shader.TileMode.CLAMP)
    // Combine paper tint, diffuse shading and the narrow rim highlight in one pass.
    // Using the rolled mesh for the ink keeps the underside mirrored on both renderers.
    private val paper = LinearGradient(0f, 0f, NotePage.NX, NotePage.NY,
        intArrayOf(0x9ffff4dd.toInt(), 0xa7f9ead4.toInt(), 0xb1d6c6b2.toInt(),
            0xbef5e6ce.toInt(), 0xd6fff8eb.toInt(), 0xdbe7d9c2.toInt(), 0xdab9a992.toInt()),
        floatArrayOf(0f, .22f, .46f, .72f, .88f, .96f, 1f), Shader.TileMode.CLAMP)
    // A single cut line in page coordinates. Reveal it as the fracture advances
    // rather than re-generating a regular sawtooth or making the fibers shimmer.
    private val binding = Path().apply {
        moveTo(0f, 0f)
        lineTo(480f, 0f)
        var seed = 971
        var depth = 4f
        for (x in 480 downTo 0) {
            seed = seed * 1664525 + 1013904223
            depth += (4.2f - depth) * .16f + (seed ushr 24) / 140f - .91f
            val tip = if ((seed and 63) == 0) 2.3f else 0f
            lineTo(x.toFloat(), depth.coerceIn(1.6f, 7.2f) + tip)
        }
        close()
    }

    private fun drawShader(canvas: Canvas, leaf: Bitmap, underneath: Bitmap, bounds: RectF, progress: Float): Boolean {
        if (allowShader && !failed && Build.VERSION.SDK_INT >= 33 && canvas.isHardwareAccelerated) {
            try {
                val gpu = shader ?: NotePageShader().also { shader = it }
                mesh.pose(progress)
                gpu.draw(canvas, leaf, underneath, bounds, mesh)
                drawTear(canvas)
                return true
            } catch (_: IllegalArgumentException) {
                // A rejected driver/compiler program must not interrupt playback.
                failed = true
                shader = null
            }
        }
        return false
    }

    /** Pay first-use driver work on a still, already visible narrated page. */
    fun drawFlat(canvas: Canvas, page: Bitmap, bounds: RectF) {
        if (drawShader(canvas, page, page, bounds, 0f)) release()
        else canvas.drawBitmap(page, null, bounds, bitmap)
    }

    fun draw(canvas: Canvas, leaf: Bitmap, underneath: Bitmap, bounds: RectF, progress: Float) {
        if (progress <= 0f || progress >= 1f) {
            canvas.drawBitmap(if (progress <= 0f) leaf else underneath, null, bounds, bitmap)
            return
        }
        if (drawShader(canvas, leaf, underneath, bounds, progress)) return
        mesh.project(progress)
        canvas.save()
        canvas.clipRect(bounds)
        // The still-flat corner is opaque. While the curl is small, the incoming
        // image can only show through a fraction of the full screen.
        val start = mesh.stationaryEdge
        if (start > 480f * mesh.nx && !leaf.hasAlpha()) {
            val left = ((start - 640f * mesh.ny) / mesh.nx - 1f).coerceAtLeast(0f)
            val top = ((start - 480f * mesh.nx) / mesh.ny - 1f).coerceAtLeast(0f)
            canvas.save()
            if (canvas.clipRect(left, top, 480f, 640f)) canvas.drawBitmap(underneath, null, bounds, bitmap)
            canvas.restore()
        } else {
            canvas.drawBitmap(underneath, null, bounds, bitmap)
        }
        if (mesh.edge > 0f) {
            drawShadow(canvas)
            canvas.drawBitmapMesh(leaf, NotePage.COLUMNS, NotePage.ROWS, mesh.points, 0, null, 0, bitmap)
            if (mesh.backVisible) drawReverse(canvas, leaf)
        }
        drawTear(canvas)
        canvas.restore()
    }

    private fun drawTear(canvas: Canvas) {
        if (mesh.tear >= 480f || mesh.flight >= .85f) return
        val fade = 1f - mesh.flight / .85f
        seamShadow.alpha = (76f * fade).toInt()
        fibers.alpha = (255f * fade).toInt()
        canvas.save()
        canvas.clipRect(mesh.tear, 0f, 480f, 14f)
        canvas.scale(1f, fade)
        canvas.translate(0f, 2f)
        canvas.drawPath(binding, seamShadow)
        canvas.translate(0f, -2f)
        canvas.drawPath(binding, fibers)
        canvas.restore()
    }

    private fun gradient(shader: Shader, start: Float, span: Float) {
        matrix.setSinCos(mesh.ny * NotePage.NX - mesh.nx * NotePage.NY,
            mesh.nx * NotePage.NX + mesh.ny * NotePage.NY)
        matrix.postScale(span, span)
        matrix.postTranslate(start * mesh.nx, start * mesh.ny)
        shader.setLocalMatrix(matrix)
        shade.shader = shader
    }

    private fun drawReverse(canvas: Canvas, leaf: Bitmap) {
        val back = mesh.underside
        band.rewind()
        band.moveTo(back[mesh.outline.first()], back[mesh.outline.first() + 1])
        for (i in mesh.outline) band.lineTo(back[i], back[i + 1])
        band.close()
        canvas.drawBitmapMesh(leaf, NotePage.COLUMNS, NotePage.ROWS, back, 0, null, 0, bitmap)
        gradient(paper, mesh.edge - 84f, 84f)
        shade.alpha = 255
        canvas.drawPath(band, shade)
    }

    private fun drawShadow(canvas: Canvas) {
        if (mesh.lift <= 0f) return
        val end = 74f * mesh.lift
        val points = mesh.points
        band.rewind()
        band.moveTo(points[mesh.outline.first()], points[mesh.outline.first() + 1])
        for (i in mesh.outline) band.lineTo(points[i], points[i + 1])
        for (n in mesh.outline.indices.reversed()) {
            val i = mesh.outline[n]
            val distance = mesh.edge - (points[i] * mesh.nx + points[i + 1] * mesh.ny)
            val spread = (end - distance).coerceIn(0f, end)
            band.lineTo(points[i] + mesh.nx * spread, points[i + 1] + mesh.ny * spread)
        }
        band.close()
        gradient(shadow, mesh.edge, end)
        shade.alpha = (255f * mesh.lift * (mesh.edge / 74f).coerceAtMost(1f)).toInt()
        canvas.drawPath(band, shade)
    }
}
