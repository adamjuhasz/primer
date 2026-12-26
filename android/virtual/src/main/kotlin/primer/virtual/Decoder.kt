package primer.virtual

import java.awt.image.BufferedImage
import java.awt.image.DataBufferByte
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.io.IOException
import java.util.concurrent.ScheduledThreadPoolExecutor
import java.util.concurrent.TimeUnit
import javax.imageio.ImageIO
import javax.imageio.stream.MemoryCacheImageInputStream

private const val LIMIT = 512 * 1024
private fun pixels() = BufferedImage(480, 640, BufferedImage.TYPE_3BYTE_BGR)
private fun BufferedImage.bytes() = (raster.dataBuffer as DataBufferByte).data

// A child JVM with no window. Only length-bounded, hash-checked JPEGs cross
// this pipe. A full frame has exactly 480 * 640 * 3 bytes. No object streams.
object Decoder {
    @JvmStatic fun main(args: Array<String>) {
        val input = DataInputStream(System.`in`.buffered())
        val output = DataOutputStream(System.out.buffered())
        val jpeg = ImageIO.getImageReadersByFormatName("JPEG").next()
        try {
            while (true) {
                val command = input.read()
                if (command == -1) return
                require(command in 0..1)
                val size = input.readInt()
                require(size in 1..LIMIT)
                val raw = ByteArray(size)
                input.readFully(raw)
                val image = MemoryCacheImageInputStream(raw.inputStream()).use { data ->
                    jpeg.input = data
                    require(jpeg.getWidth(0) == 480 && jpeg.getHeight(0) == 640)
                    val params = jpeg.defaultReadParam.apply { destination = pixels() }
                    jpeg.read(0, params)
                }
                jpeg.reset()
                output.writeByte(1)
                if (command == 1) output.write(image.bytes())
                output.flush()
            }
        } finally { jpeg.dispose() }
    }
}

/** One caller on the book thread. Retry a dead decoder once while retaining the prior display. */
internal class Worker : AutoCloseable {
    private val timeout = ScheduledThreadPoolExecutor(1) { r ->
        Thread(r, "decoder-deadline").apply { isDaemon = true }
    }.apply { removeOnCancelPolicy = true }
    private var child: Process? = null
    private lateinit var requests: DataOutputStream
    private lateinit var responses: DataInputStream
    internal var launches = 0
        private set

    private fun start(): Process {
        val jvm = File(System.getProperty("java.home"), "bin/java")
        val cp = System.getProperty("primer.workerClasspath", System.getProperty("java.class.path"))
        val process = ProcessBuilder(jvm.path, "-Djava.awt.headless=true", "-Xmx64m",
            "-cp", cp, Decoder::class.java.name).redirectError(ProcessBuilder.Redirect.DISCARD).start()
        child = process
        launches++
        requests = DataOutputStream(process.outputStream)
        responses = DataInputStream(process.inputStream)
        return process
    }

    fun decode(bytes: ByteArray, render: Boolean): BufferedImage? {
        require(bytes.size in 1..LIMIT)
        repeat(2) { attempt ->
            val process = child ?: start()
            val alarm = timeout.schedule({ process.destroyForcibly() }, 5, TimeUnit.SECONDS)
            try {
                requests.writeByte(if (render) 1 else 0)
                requests.writeInt(bytes.size)
                requests.write(bytes)
                requests.flush()
                if (responses.read() != 1) throw IOException("Incomplete decode")
                if (!render) return null
                return pixels().also { responses.readFully(it.bytes()) }
            } catch (error: IOException) {
                stop()
                if (attempt == 1) throw error
            } finally { alarm.cancel(false) }
        }
        error("Retry exhausted")
    }

    internal fun killForTest() {
        check(checkNotNull(child).destroyForcibly().waitFor(2, TimeUnit.SECONDS))
    }

    private fun stop() {
        val process = child ?: return
        child = null
        process.destroyForcibly()
        check(process.waitFor(2, TimeUnit.SECONDS))
        process.inputStream.close()
        process.outputStream.close()
    }

    override fun close() {
        try { stop() } finally { timeout.shutdownNow() }
    }
}
