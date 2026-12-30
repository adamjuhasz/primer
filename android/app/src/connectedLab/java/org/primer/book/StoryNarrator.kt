package org.primer.book

import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.Handler
import android.os.Looper
import java.io.File

/** Only local files from the story cache. No synthesis or retry on playback. */
internal class StoryNarrator(
    private val load: (Int, (File?) -> Unit) -> Unit,
    private val diagnostics: ReaderDiagnostics?
) : PageNarration {
    private val main = Handler(Looper.getMainLooper())
    private var visit = 0L
    private var player: MediaPlayer? = null
    private var released = false

    override var busy = false
        private set

    // A dropped disk callback, an unresponsive decoder or missing completion must
    // never lock the reader. Only one deadline is live, cancelled on focus loss.
    private val timeout = Runnable { diagnostics?.signal(ReaderSignal.AUDIO_TIMEOUT); stop() }
    private fun arm(millis: Long) {
        main.removeCallbacks(timeout)
        main.postDelayed(timeout, millis)
    }

    override fun play(page: Int, completed: () -> Unit) {
        if (released) return
        stop()
        diagnostics?.signal(ReaderSignal.AUDIO_REQUEST)
        busy = true
        // A very short first narration can catch up with speech queued for the next panel.
        arm(18_000L)
        val ticket = visit
        try {
            load(page) { file ->
                main.post {
                    if (visit != ticket) return@post
                    visit++ // consume even an empty result
                    if (file != null) prepare(file, completed) else stop()
                }
            }
        } catch (_: Exception) {
            stop()
        }
    }

    private fun prepare(file: File, completed: () -> Unit) {
        try {
            arm(3000L)
            val audio = MediaPlayer()
            player = audio
            audio.setAudioAttributes(AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build())
            audio.setOnCompletionListener {
                if (player === it) {
                    diagnostics?.signal(ReaderSignal.AUDIO_COMPLETE)
                    releasePlayer()
                    completed()
                }
            }
            audio.setOnErrorListener { failed, _, _ ->
                if (player === failed) stop()
                true
            }
            audio.setOnPreparedListener {
                if (player === it) {
                    try {
                        val duration = it.duration.toLong()
                        arm(if (duration > 0) duration.coerceAtMost(90_000L) + 2000L else 45_000L)
                        it.start()
                        diagnostics?.signal(ReaderSignal.AUDIO_START)
                    } catch (_: Exception) { stop() }
                }
            }
            file.inputStream().use { audio.setDataSource(it.fd) }
            audio.prepareAsync()
        } catch (_: Exception) {
            stop()
        }
    }

    override fun stop() {
        if (busy) diagnostics?.signal(ReaderSignal.AUDIO_STOP)
        releasePlayer()
    }

    private fun releasePlayer() {
        busy = false
        main.removeCallbacks(timeout)
        visit++
        val old = player
        player = null
        old?.release()
    }

    override fun release() {
        released = true
        stop()
    }
}
