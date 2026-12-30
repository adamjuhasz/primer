package org.primer.speech

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import org.vosk.LibVosk
import org.vosk.LogLevel
import org.vosk.Model
import org.vosk.Recognizer
import java.io.File
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import java.util.zip.ZipInputStream

/** One recognizer shared by successive turns in the reader process. No network or audio files. */
class LocalSpeech(private val app: Context) {
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var model: Model? = null
    private val warming = AtomicBoolean()
    private val busy = AtomicBoolean()
    private val manager = app.getSystemService(AudioManager::class.java)

    fun permitted(): Boolean = app.checkSelfPermission(Manifest.permission.RECORD_AUDIO) ==
        PackageManager.PERMISSION_GRANTED && !manager.isMicrophoneMute

    /** At most one worker loads immutable model data. This path never creates an AudioRecord. */
    fun prepare() {
        if (model != null || !permitted() || !warming.compareAndSet(false, true)) return
        Thread({
            try {
                loadModel()
            } catch (_: Exception) {
                // A later explicit turn can retry after, for example, low storage.
            } catch (_: LinkageError) {
                // An incompatible native library must not crash the locked reader.
            } finally {
                warming.set(false)
            }
        }, "story-model").start()
    }

    val ready get() = model != null

    interface Input {
        fun finish(releaseTime: Long)
        fun cancel()
    }

    /** The microphone thread closes independently of model loading and native inference. */
    fun listen(deadline: Long, partial: (String) -> Unit, complete: (String?) -> Unit): Input? =
        start({ deadline }, false, partial, complete)

    /** A nonblocking, thread-safe absolute uptime deadline refreshed by authenticated held events. */
    fun listen(deadline: () -> Long, partial: (String) -> Unit, complete: (String?) -> Unit,
               deliveryMs: Long = SpeechHold.DELIVERY_MS): Input? =
        start(deadline, true, partial, complete, deliveryMs)

    private fun start(deadline: () -> Long, rolling: Boolean, partial: (String) -> Unit,
                      complete: (String?) -> Unit, deliveryMs: Long = SpeechHold.DELIVERY_MS): Input? {
        if (!permitted() || !busy.compareAndSet(false, true)) return null
        val turn = Capture(deadline, rolling, partial, complete, deliveryMs)
        Thread(turn::decode, "story-speech").start()
        Thread(turn::record, "story-mic").start()
        return turn
    }

    private class Frame(val pcm: ShortArray, val capturedBy: Long)

    private inner class Capture(
        private val deadline: () -> Long,
        private val rolling: Boolean,
        private val partial: (String) -> Unit,
        private val complete: (String?) -> Unit,
        deliveryMs: Long
    ) : Input {
        private val cutoff = ReleaseCutoff(deliveryMs)
        private val released get() = cutoff.released
        @Volatile private var canceled = false
        @Volatile private var closed = false
        private val audio = ArrayBlockingQueue<Frame>(160) // at most eight seconds of PCM
        private val pendingPreview = AtomicReference<String?>()

        private fun publish(words: String) {
            if (pendingPreview.getAndSet(words) == null) main.post {
                val latest = pendingPreview.getAndSet(null)
                if (latest != null && !released && !canceled) partial(latest)
            }
        }

        override fun finish(releaseTime: Long) {
            val now = SystemClock.uptimeMillis()
            if (!runCatching { now < deadline() }.getOrDefault(false) ||
                !cutoff.end(releaseTime, now)) cancel()
        }
        override fun cancel() { canceled = true }

        private fun valid() = !canceled && SystemClock.uptimeMillis() < deadline() && permitted() &&
            app.getSystemService(android.os.PowerManager::class.java).isInteractive

        @android.annotation.SuppressLint("MissingPermission") // checked again before startRecording
        fun record() {
            var mic: AudioRecord? = null
            try {
                if (released || !valid()) return
                val min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT)
                check(min in 1..65536)
                mic = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE,
                    AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(6400, min))
                check(mic.state == AudioRecord.STATE_INITIALIZED)
                if (released || !valid()) return
                mic.startRecording()
                check(mic.recordingState == AudioRecord.RECORDSTATE_RECORDING)
                publish("")
                var frame = ShortArray(FRAME)
                var offset = 0
                while (!released && !canceled) {
                    check(valid())
                    val count = mic.read(frame, offset, FRAME - offset, AudioRecord.READ_NON_BLOCKING)
                    check(count >= 0)
                    offset += count
                    if (offset == FRAME) {
                        check(audio.offer(Frame(frame, SystemClock.uptimeMillis())))
                        frame = ShortArray(FRAME)
                        offset = 0
                    } else Thread.sleep(10)
                }
                // Never extend a partial frame across an asynchronous release.
                frame.fill(0)
            } catch (_: Exception) {
                cancel()
            } finally {
                runCatching { mic?.stop() }
                runCatching { mic?.release() }
                closed = true
            }
        }

        fun decode() {
            var result: String? = null
            try {
                if (canceled) return
                newDecoder(rolling).use { decoder ->
                    while (!canceled && (!closed || audio.isNotEmpty())) {
                        val frame = audio.poll(50, TimeUnit.MILLISECONDS) ?: continue
                        // The relay carries physical key time. Keep the last delivery window
                        // out of the decoder so a delayed UP cannot publish later speech.
                        while (!canceled && cutoff.waitForRelease(frame.capturedBy, SystemClock.uptimeMillis())) {
                            SystemClock.sleep(10)
                        }
                        val pcm = frame.pcm
                        if (canceled || !cutoff.includes(frame.capturedBy)) {
                            pcm.fill(0)
                            continue
                        }
                        val preview = try { decoder.feed(pcm) } finally { pcm.fill(0) }
                        if (preview != null) publish(preview)
                    }
                    if (released && !canceled && permitted()) result = decoder.finish()
                }
            } catch (_: Exception) {
                cancel()
            } catch (_: LinkageError) {
                cancel()
            } finally {
                if (!closed) cancel()
                while (!closed) SystemClock.sleep(10)
                audio.forEach { it.pcm.fill(0) }
                audio.clear()
                busy.set(false)
                main.post { complete(if (canceled) null else result) }
            }
        }
    }

    @Synchronized internal fun loadModel(): Model = model ?: run {
        LibVosk.setLogLevel(LogLevel.WARNINGS)
        Model(installModel().absolutePath).also { model = it }
    }

    internal fun newDecoder(rolling: Boolean = false) = LiveDecoder(Recognizer(loadModel(), RATE.toFloat(),
        JSONArray(StoryGrammar.entries).toString()), rolling)

    private fun installModel(): File {
        val base = File(app.noBackupFilesDir, MODEL)
        if (base.isDirectory) return base
        val temp = File(app.noBackupFilesDir, "$MODEL.partial")
        temp.deleteRecursively()
        check(temp.mkdir())
        // The ZIP is a hash-pinned APK asset, never a user-selected archive.
        ZipInputStream(app.assets.open("$MODEL.zip").buffered()).use { zip ->
            var total = 0L
            var count = 0
            val buffer = ByteArray(65536)
            while (true) {
                val entry = zip.nextEntry ?: break
                if (entry.isDirectory) continue
                check(++count <= 14 && entry.name.startsWith("$MODEL/"))
                val output = File(temp, entry.name.removePrefix("$MODEL/"))
                check(output.canonicalPath.startsWith(temp.canonicalPath + "/") && !output.exists())
                output.parentFile!!.mkdirs()
                output.outputStream().buffered().use { out ->
                    while (true) {
                        val n = zip.read(buffer)
                        if (n < 0) break
                        total += n
                        check(total <= 70898967L)
                        out.write(buffer, 0, n)
                    }
                }
            }
            check(count == 14 && total == 70898967L)
        }
        check(temp.renameTo(base))
        return base
    }

    private companion object {
        const val MODEL = "vosk-model-small-en-us-0.15"
        const val RATE = 16000
        const val FRAME = RATE / 20
    }
}

/** Decoding endpoints are pauses. Only an explicit release can finish the story idea. */
internal class LiveDecoder(private val recognizer: Recognizer, rolling: Boolean) : AutoCloseable {
    private val segments = Segments(rolling)
    private val samples = SampleWindow()
    private var finished = false

    fun feed(pcm: ShortArray): String? {
        check(!finished)
        require(pcm.size in 1..800)
        val endpoint = recognizer.acceptWaveForm(pcm, pcm.size)
        val update = samples.advance(pcm.size, endpoint)
        val json = when (update) {
            SampleWindow.Update.NONE -> return null
            SampleWindow.Update.PARTIAL -> recognizer.partialResult
            SampleWindow.Update.ENDPOINT -> recognizer.result
            SampleWindow.Update.ROTATE -> recognizer.finalResult
        }
        val confirmed = update != SampleWindow.Update.PARTIAL
        return segments.accept(JSONObject(json).getString(if (confirmed) "text" else "partial"), confirmed)
    }

    fun finish(): String? {
        if (finished || !samples.enough) return null
        finished = true
        val tail = if (samples.active) JSONObject(recognizer.finalResult).getString("text") else ""
        return segments.finish(tail)
    }

    override fun close() { recognizer.close() }
}
