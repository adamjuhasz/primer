package org.primer.book

import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.Handler
import android.os.Looper
import java.io.File

/** Only local files from the story cache. No synthesis or retry on playback. */
internal class StoryNarrator(
    private val load: (Int, (File?) -> Unit) -> Unit
) : PageNarration {
    private val main = Handler(Looper.getMainLooper())
    private var visit = 0L
    private var player: MediaPlayer? = null
    private var released = false

    override fun play(page: Int) {
        if (released) return
        stop()
        val ticket = visit
        try {
            load(page) { file ->
                main.post {
                    if (visit != ticket) return@post
                    visit++ // consume even an empty result
                    if (file != null) prepare(file)
                }
            }
        } catch (_: Exception) {
            stop()
        }
    }

    private fun prepare(file: File) {
        try {
            val audio = MediaPlayer()
            player = audio
            audio.setAudioAttributes(AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build())
            audio.setOnCompletionListener { if (player === it) stop() }
            audio.setOnErrorListener { failed, _, _ ->
                if (player === failed) stop()
                true
            }
            audio.setOnPreparedListener {
                if (player === it) {
                    try { it.start() } catch (_: IllegalStateException) { stop() }
                }
            }
            file.inputStream().use { audio.setDataSource(it.fd) }
            audio.prepareAsync()
        } catch (_: Exception) {
            stop()
        }
    }

    override fun stop() {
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
