package org.primer.book

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.HardwareRenderer
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.RectF
import android.graphics.RenderNode
import android.media.Image
import android.media.ImageReader
import android.os.Bundle
import android.os.Debug
import android.os.Process
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Test

/** Offscreen HWUI microbenchmark. Fixed animation times, unpaced draws, one image in flight.
 * Wall time includes acquiring and mapping the output, not display scanout or a vsync budget.
 */
class PixelCloudBenchmark {
    private companion object {
        const val W = 480
        const val H = 640
        const val FRAMES = 60
    }

    private val bounds = RectF(0f, 0f, W.toFloat(), H.toFloat())
    private val root = RenderNode("CloudBenchmark").apply { setPosition(0, 0, W, H) }

    private fun report(message: String) {
        InstrumentationRegistry.getInstrumentation().sendStatus(2, Bundle().apply {
            putString("stream", "\nPixelCloudBenchmark $message\n")
        })
    }

    private fun fixture(incoming: Boolean): Bitmap {
        val pixels = IntArray(W * H) {
            val x = it % W
            val y = it / W
            val r = 48 + (x * 192 / W)
            val b = 48 + (y * 192 / H)
            if (incoming) Color.rgb(255 - b, 224, r) else Color.rgb(r, 80, b)
        }
        return Bitmap.createBitmap(pixels, W, H, Bitmap.Config.ARGB_8888)
    }

    private fun submit(renderer: HardwareRenderer, reader: ImageReader): Image {
        val status = renderer.createRenderRequest().setWaitForPresent(true).syncAndDraw()
        check(status == HardwareRenderer.SYNC_OK || status == HardwareRenderer.SYNC_REDRAW_REQUESTED) {
            "HWUI did not render a complete frame (status=$status)"
        }
        return checkNotNull(reader.acquireNextImage()) { "No queued HWUI frame" }
    }

    // A hardware canvas alone does not prove that the driver actually draws colored vertices.
    private fun probe(renderer: HardwareRenderer, reader: ImageReader) {
        val canvas = root.beginRecording()
        try {
            check(canvas.isHardwareAccelerated)
            canvas.drawColor(Color.BLACK)
            val triangle = floatArrayOf(50f, 100f, 430f, 100f, 240f, 600f)
            canvas.drawVertices(Canvas.VertexMode.TRIANGLES, triangle.size, triangle, 0, null, 0,
                IntArray(triangle.size) { Color.GREEN }, 0, null, 0, 0, Paint().apply { color = Color.WHITE })
        } finally {
            root.endRecording()
        }
        submit(renderer, reader).use { image ->
            val plane = image.planes.single()
            val offset = H / 2 * plane.rowStride + W / 2 * plane.pixelStride
            val bytes = plane.buffer
            fun channel(index: Int) = bytes[index].toInt() and 255
            val center = (0..3).map { channel(offset + it) }
            report("HWUI ${W}x$H triangleCenterRGBA=$center")
            check(center[0] < 16 && center[1] > 239 && center[2] < 16 && channel(1) < 16) {
                "drawVertices hardware color probe failed"
            }
        }
    }

    private enum class Route { LEGACY, ORBIT, RETURN }

    private class Times {
        val record = LongArray(FRAMES)
        val submit = LongArray(FRAMES)
        val wall = LongArray(FRAMES)

        fun summary(): String {
            fun stats(values: LongArray): String {
                val sorted = values.sortedArray()
                return "${values.sum() / FRAMES / 1000}/${sorted[(FRAMES * 95 - 1) / 100] / 1000}"
            }
            return "mean/p95_us recordThread=${stats(record)} submitThread=${stats(submit)} " +
                "wallWithReadback=${stats(wall)} serialFramesPerSec=${FRAMES * 1_000_000_000L / wall.sum()}"
        }
    }

    @Test fun compareOffscreen() {
        val source = fixture(false)
        val target = fixture(true)
        val legacy = LegacyPixelCloud()
        val cloud = PixelCloud()
        val reader = ImageReader.newInstance(W, H, PixelFormat.RGBA_8888, 2)
        val renderer = HardwareRenderer()
        try {
            renderer.setSurface(reader.surface)
            renderer.setContentRoot(root)
            probe(renderer, reader)
            val arrival = 2_000L - PixelCloud.RETURN_MS
            fun run(route: Route, pass: Int) {
                val times = Times()
                var arrived = false
                val processStart = Process.getElapsedCpuTime()
                for (frame in 0 until FRAMES) {
                    val elapsed = 2_000L * frame / FRAMES
                    val remaining = 24_500L - elapsed
                    val start = System.nanoTime()
                    val cpu = Debug.threadCpuTimeNanos()
                    if (frame == 0) {
                        if (route == Route.LEGACY) legacy.sample(source) else cloud.sample(source)
                    }
                    if (route == Route.RETURN && !arrived && elapsed >= arrival) {
                        cloud.arrive(target, arrival)
                        arrived = true
                    }
                    val canvas = root.beginRecording()
                    try {
                        if (route == Route.LEGACY) legacy.draw(canvas, source, bounds, elapsed, remaining)
                        else cloud.draw(canvas, if (arrived) target else source, bounds, elapsed, remaining)
                    } finally {
                        root.endRecording()
                    }
                    times.record[frame] = Debug.threadCpuTimeNanos() - cpu
                    submit(renderer, reader).use { image ->
                        times.submit[frame] = Debug.threadCpuTimeNanos() - cpu
                        // Lock the buffer to fence this draw before mutating legacy's bitmap.
                        val plane = image.planes.single()
                        val buffer = plane.buffer
                        buffer.get(0)
                        if (pass == 0 && frame == FRAMES / 2) {
                            // A blank background with a missing cloud must not count as a fast path.
                            var colorful = 0
                            for (y in 0 until H step 8) for (x in 0 until W step 8) {
                                val p = y * plane.rowStride + x * plane.pixelStride
                                if ((buffer[p].toInt() and 255) > 64) colorful++
                            }
                            check(colorful > 10) { "No cloud pixels for $route" }
                        }
                    }
                    times.wall[frame] = System.nanoTime() - start
                }
                val processMs = Process.getElapsedCpuTime() - processStart
                if (pass > 0) report("route=$route pass=$pass frames=$FRAMES processCpuMs=$processMs ${times.summary()}")
            }
            // Warm up shader compilation and bitmap allocation, then reverse order for the second pass.
            val routes = Route.values()
            for (route in routes) run(route, 0)
            for (route in routes) run(route, 1)
            for (route in routes.reversed()) run(route, 2)
        } finally {
            renderer.destroy()
            root.discardDisplayList()
            reader.close()
            source.recycle()
            target.recycle()
        }
    }
}
