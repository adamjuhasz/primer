package org.primer.book

import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.HardwareRenderer
import android.graphics.PixelFormat
import android.graphics.RectF
import android.graphics.RenderNode
import android.media.ImageReader
import android.os.Build
import android.os.Bundle
import android.os.Debug
import android.os.Process
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Test

/** Unpaced, single-flight HWUI draws including buffer mapping. No display scanout. */
class NotePageBenchmark {
    private companion object {
        const val W = 480
        const val H = 640
        const val FRAMES = 60
    }

    private fun fixture(incoming: Boolean): Bitmap {
        val pixels = IntArray(W * H) {
            val shade = 32 + (it % W + it / W) / 10
            if (incoming) Color.rgb(shade, 64, 224) else Color.rgb(224, 64, shade)
        }
        return Bitmap.createBitmap(pixels, W, H, Bitmap.Config.ARGB_8888).apply { setHasAlpha(false) }
    }

    private fun stats(values: LongArray): String =
        "${values.sum() / FRAMES / 1000}/${values.sortedArray()[56] / 1000}"

    @Test fun compareOffscreen() = runPasses(allowShader = true)
    @Test fun meshOffscreen() = runPasses(allowShader = false)

    private fun runPasses(allowShader: Boolean) {
        val leaf = fixture(false)
        val under = fixture(true)
        val paper = NotePageRenderer(allowShader)
        val bounds = RectF(0f, 0f, W.toFloat(), H.toFloat())
        val root = RenderNode("NotePageBenchmark").apply { setPosition(0, 0, W, H) }
        val reader = ImageReader.newInstance(W, H, PixelFormat.RGBA_8888, 2)
        val renderer = HardwareRenderer()
        try {
            renderer.setSurface(reader.surface)
            renderer.setContentRoot(root)
            var firstEffectUs = 0L
            for (pass in 0..2) {
                val wall = LongArray(FRAMES)
                val record = LongArray(FRAMES)
                val processStart = Process.getElapsedCpuTime()
                for (frame in 0 until FRAMES) {
                    val start = System.nanoTime()
                    val cpu = Debug.threadCpuTimeNanos()
                    val canvas = root.beginRecording()
                    try {
                        check(canvas.isHardwareAccelerated)
                        if (pass == 0 && frame == 0 && allowShader) {
                            paper.drawFlat(canvas, leaf, bounds)
                        } else {
                            paper.draw(canvas, leaf, under, bounds, frame.toFloat() / (FRAMES - 1))
                        }
                    } finally {
                        root.endRecording()
                    }
                    record[frame] = Debug.threadCpuTimeNanos() - cpu
                    val status = renderer.createRenderRequest().setWaitForPresent(true).syncAndDraw()
                    check(status == HardwareRenderer.SYNC_OK || status == HardwareRenderer.SYNC_REDRAW_REQUESTED)
                    checkNotNull(reader.acquireNextImage()).use { image ->
                        val plane = image.planes.single()
                        val bytes = plane.buffer
                        bytes.get(0)
                        if (pass == 0 && frame in listOf(0, FRAMES / 2, FRAMES - 1)) {
                            var red = 0
                            var blue = 0
                            for (y in 8 until H step 16) for (x in 8 until W step 16) {
                                val offset = y * plane.rowStride + x * plane.pixelStride
                                val r = bytes[offset].toInt() and 255
                                val b = bytes[offset + 2].toInt() and 255
                                check((bytes[offset + 3].toInt() and 255) == 255)
                                if (frame == 0) {
                                    check(kotlin.math.abs(r - 224) <= 2)
                                    check(kotlin.math.abs(b - (32 + (x + y) / 10)) <= 2)
                                }
                                if (r > b + 40) red++
                                if (b > r + 40) blue++
                            }
                            val samples = W / 16 * (H / 16)
                            check(when (frame) {
                                0 -> red == samples
                                FRAMES - 1 -> blue == samples
                                else -> red > 0 && blue > 0
                            }) { "Unexpected pixels at frame $frame: red=$red blue=$blue" }
                            if (frame == FRAMES / 2) {
                                // The right side has torn loose, but the first few
                                // rows on the left must still contain the original ink.
                                for (y in 0..8) for (x in 4..96 step 4) {
                                    val offset = y * plane.rowStride + x * plane.pixelStride
                                    check((bytes[offset].toInt() and 255) in 222..226)
                                    val blueChannel = bytes[offset + 2].toInt() and 255
                                    check(kotlin.math.abs(blueChannel - (32 + (x + y) / 10)) <= 2)
                                }
                            }
                        }
                    }
                    wall[frame] = System.nanoTime() - start
                }
                val processMs = Process.getElapsedCpuTime() - processStart
                check(paper.usingShader == (allowShader && Build.VERSION.SDK_INT >= 33))
                paper.release()
                // Measure the first curl separately from the initial flat frame.
                if (pass == 0) firstEffectUs = wall[1] / 1000
                if (pass > 0) {
                    val path = if (paper.usingShader) "shader" else "mesh"
                    val message = "NotePageBenchmark $path pass=$pass frames=$FRAMES processCpuMs=$processMs " +
                        "firstEffectUs=$firstEffectUs " +
                        "mean/p95_us recordThread=${stats(record)} wallWithReadback=${stats(wall)} " +
                        "over16.7ms=${wall.count { it > 16_700_000 }} over33.3ms=${wall.count { it > 33_300_000 }}"
                    InstrumentationRegistry.getInstrumentation().sendStatus(2, Bundle().apply {
                        putString("stream", "\n$message\n")
                    })
                }
            }
        } finally {
            renderer.destroy()
            root.discardDisplayList()
            paper.release()
            reader.close()
            leaf.recycle()
            under.recycle()
        }
    }
}
