package org.primer.book

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader

/** A top-bound leaf with a curved paper underside and a soft shadow on the page beneath. */
internal class NotePageRenderer {
    private val mesh = NotePage()
    private val bitmap = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val stock = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0x9efff4dd.toInt() }
    private val fibers = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xfffff7e6.toInt() }
    private val seamShadow = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0x550e0d14 }
    private val shade = Paint(Paint.ANTI_ALIAS_FLAG)
    private val matrix = Matrix()
    private val band = Path()
    private val shadow = LinearGradient(0f, 0f, NotePage.NX, NotePage.NY,
        intArrayOf(0x9b171025.toInt(), 0x45171025, 0x00171025),
        floatArrayOf(0f, .32f, 1f), Shader.TileMode.CLAMP)
    private val paper = LinearGradient(0f, 0f, NotePage.NX, NotePage.NY,
        intArrayOf(0x00000000, 0x28150f22, 0x43fff5e3, 0x92fff7ed.toInt(), 0x66523d2d),
        floatArrayOf(0f, .25f, .5f, .78f, 1f), Shader.TileMode.CLAMP)

    fun draw(canvas: Canvas, leaf: Bitmap, underneath: Bitmap, bounds: RectF, progress: Float) {
        canvas.drawBitmap(if (progress <= 0f) leaf else underneath, null, bounds, bitmap)
        if (progress <= 0f || progress >= 1f) return
        mesh.project(progress)
        canvas.save()
        canvas.clipRect(bounds)
        drawShadow(canvas)
        canvas.drawBitmapMesh(leaf, NotePage.COLUMNS, NotePage.ROWS, mesh.points, 0, null, 0, bitmap)
        drawReverse(canvas, leaf)
        drawTear(canvas)
        canvas.restore()
    }

    private fun drawTear(canvas: Canvas) {
        if (mesh.tear >= 480f || mesh.flight >= .85f) return
        val fade = (1f - mesh.flight / .85f).coerceIn(0f, 1f)
        // The exposed strip stays on the binding. Its cut edge has a repeating
        // fine tooth plus a few longer torn fibers, fixed in page coordinates.
        band.rewind()
        band.moveTo(mesh.tear, 0f)
        band.lineTo(480f, 0f)
        for (x in 480 downTo mesh.tear.toInt() step 3) {
            val tooth = 3 + (x * 17 % 7) + if (x % 39 == 0) 5 else 0
            band.lineTo(x.toFloat(), tooth * fade)
        }
        band.close()
        seamShadow.alpha = (95f * fade).toInt()
        fibers.alpha = (255f * fade).toInt()
        canvas.save()
        canvas.translate(0f, 4f * fade)
        canvas.drawPath(band, seamShadow)
        canvas.restore()
        canvas.drawPath(band, fibers)
    }

    private fun gradient(shader: Shader, start: Float, span: Float) {
        matrix.setScale(span, span)
        matrix.postTranslate(start * NotePage.NX, start * NotePage.NY)
        shader.setLocalMatrix(matrix)
        shade.shader = shader
        shade.alpha = (255f * mesh.lift).toInt()
    }

    private fun drawReverse(canvas: Canvas, leaf: Bitmap) {
        val back = mesh.underside
        band.rewind()
        band.moveTo(back[mesh.outline.first()], back[mesh.outline.first() + 1])
        for (i in mesh.outline) band.lineTo(back[i], back[i + 1])
        band.close()
        canvas.drawBitmapMesh(leaf, NotePage.COLUMNS, NotePage.ROWS, back, 0, null, 0, bitmap)
        // Ink shows through a warm translucent sheet, even on a Canvas
        // implementation that ignores alpha on the mesh paint.
        canvas.drawPath(band, stock)
        gradient(paper, mesh.edge - 90f, 90f)
        canvas.drawPath(band, shade)
    }

    private fun drawShadow(canvas: Canvas) {
        if (mesh.lift == 0f) return
        val end = 96f * mesh.lift
        val points = mesh.points
        band.rewind()
        band.moveTo(points[mesh.outline.first()], points[mesh.outline.first() + 1])
        for (i in mesh.outline) band.lineTo(points[i], points[i + 1])
        for (n in mesh.outline.indices.reversed()) {
            val i = mesh.outline[n]
            val distance = mesh.edge - (points[i] * NotePage.NX + points[i + 1] * NotePage.NY)
            val spread = end * (1f - distance / end).coerceIn(0f, 1f)
            band.lineTo(points[i] + NotePage.NX * spread, points[i + 1] + NotePage.NY * spread)
        }
        band.close()
        gradient(shadow, mesh.edge, end)
        canvas.drawPath(band, shade)
    }
}
