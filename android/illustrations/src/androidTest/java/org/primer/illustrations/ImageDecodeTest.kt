package org.primer.illustrations

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.os.Bundle
import android.os.Debug
import android.os.SystemClock
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.nio.ByteBuffer
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import org.junit.Test

/** Host-staged, synthetic inputs only. All output stays in memory. */
class ImageDecodeTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val models = listOf("klein", "muse", "flux", "minimax", "seedream", "riverflow")
    private val runtime = Runtime.getRuntime()
    private val status = File("/proc/self/status")

    private fun log(message: String) {
        instrumentation.sendStatus(0, Bundle().apply { putString("stream", "\n$message\n") })
    }

    private fun asset(name: String) = instrumentation.context.assets.open("$name.jpg").use {
        it.readBytes().also { bytes -> check(bytes.size in 1..8 * 1024 * 1024) }
    }

    private fun verify(bytes: ByteArray) {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        check(bounds.outWidth == 480 && bounds.outHeight == 640 && bounds.outMimeType == "image/jpeg")
    }

    private fun sheet(bytes: ByteArray): List<ByteArray> {
        val image = ImageDecoder.decodeBitmap(ImageDecoder.createSource(ByteBuffer.wrap(bytes))) { decoder, info, _ ->
            check(info.size.width in 960..4096 && info.size.height in 1280..4096)
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            decoder.setTargetSize(960, 1280)
        }
        try {
            return List(4) { index ->
                val crop = Bitmap.createBitmap(image, index % 2 * 480, index / 2 * 640, 480, 640)
                try {
                    java.io.ByteArrayOutputStream().use { output ->
                        check(crop.compress(Bitmap.CompressFormat.JPEG, 90, output))
                        output.toByteArray()
                    }
                } finally {
                    crop.recycle()
                }
            }
        } finally {
            image.recycle()
        }
    }

    private data class Memory(val rss: Long, val high: Long, val heap: Long, val native: Long) {
        fun peak(other: Memory) = Memory(maxOf(rss, other.rss), maxOf(high, other.high),
            maxOf(heap, other.heap), maxOf(native, other.native))
    }

    private fun memory(): Memory {
        val fields = status.readLines().filter { it.startsWith("VmRSS:") || it.startsWith("VmHWM:") }
            .associate { it.substringBefore(':') to it.substringAfter(':').trim().substringBefore(' ').toLong() }
        return Memory(fields.getValue("VmRSS"), fields.getValue("VmHWM"),
            (runtime.totalMemory() - runtime.freeMemory()) / 1024, Debug.getNativeHeapAllocatedSize() / 1024)
    }

    private fun measure(label: String, action: () -> Unit) {
        val initial = memory()
        val done = AtomicBoolean()
        val sampler = Executors.newSingleThreadExecutor()
        val peaks = sampler.submit<Memory> {
            var peak = initial
            while (!done.get()) {
                peak = peak.peak(memory())
                Thread.sleep(10)
            }
            peak.peak(memory())
        }
        try {
            action()
        } finally {
            done.set(true)
            sampler.shutdown()
        }
        log("IMAGE_MEMORY $label initialKiB=$initial peakKiB=${peaks.get(5, TimeUnit.SECONDS)}")
    }

    private fun now() = SystemClock.elapsedRealtimeNanos() / 1000

    @Test fun benchmark() {
        val pages = models.map { asset("$it-page") }
        val sheets = models.map { asset("$it-sheet") }
        val pool = Executors.newFixedThreadPool(3)
        try {
            verify(normalize(pages.first()))
            sheet(sheets.first()).forEach(::verify)
            measure("parallel") {
                repeat(4) { round ->
                    for (offset in models.indices) {
                        val ready = CountDownLatch(3)
                        val go = CountDownLatch(1)
                        val jobs = List(3) { lane ->
                            val i = (offset + lane) % pages.size
                            pool.submit<Pair<Long, ByteArray>> {
                                ready.countDown()
                                check(go.await(5, TimeUnit.SECONDS))
                                val start = now()
                                val output = normalize(pages[i])
                                (now() - start) to output
                            }
                        }
                        check(ready.await(5, TimeUnit.SECONDS))
                        val start = now()
                        go.countDown()
                        val results = jobs.map { it.get(15, TimeUnit.SECONDS) }
                        val wall = now() - start
                        results.forEach { verify(it.second) }
                        log("IMAGE_PAGES round=$round offset=$offset wallUs=$wall eachUs=${results.map { it.first }}")
                    }
                }
            }
            measure("sheet") {
                repeat(4) { round ->
                    sheets.forEachIndexed { index, bytes ->
                        val start = now()
                        val crops = sheet(bytes)
                        val wall = now() - start
                        crops.forEach(::verify)
                        log("IMAGE_SHEET round=$round model=${models[index]} wallUs=$wall")
                    }
                }
            }
            log("IMAGE_BENCH_COMPLETE")
        } finally {
            pool.shutdownNow()
        }
    }
}
