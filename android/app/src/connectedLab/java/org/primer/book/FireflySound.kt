package org.primer.book

import android.content.Context
import android.media.AudioAttributes
import android.media.SoundPool
import android.os.Handler
import android.os.Looper
import android.os.SystemClock

/** One asynchronously decoded mono sample, owned by the visible reader on the main thread. */
internal class FireflySound private constructor(private val pool: SoundPool) : GenerationSound {
    private val handler = Handler(Looper.getMainLooper())
    private var sample = 0
    private var stream = 0
    private var requested = false
    private var gain = 0f
    private var from = 0f
    private var target = 0f
    private var started = 0L
    private var duration = 0L

    companion object {
        fun create(context: Context): FireflySound? {
            val attributes = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
            val pool = runCatching {
                SoundPool.Builder().setMaxStreams(1).setAudioAttributes(attributes).build()
            }.getOrNull() ?: return null
            val sound = FireflySound(pool)
            pool.setOnLoadCompleteListener { _, id, status ->
                if (status == 0) {
                    sound.sample = id
                    if (sound.requested) sound.start()
                }
            }
            if (runCatching { pool.load(context, R.raw.firefly, 1) }.getOrDefault(0) != 0) return sound
            sound.release()
            return null
        }
    }

    override fun start() {
        requested = true
        if (sample == 0) return
        // Three nine-second passes cover the cloud deadline and fade even if the UI stalls.
        if (stream == 0) stream = pool.play(sample, 0f, 0f, 1, 2, 1f)
        if (stream != 0) fade(0.65f, 750L)
    }

    override fun fadeOut() {
        requested = false
        if (stream != 0) fade(0f, 600L)
    }

    private fun fade(to: Float, millis: Long) {
        handler.removeCallbacks(step)
        from = gain
        target = to
        started = SystemClock.uptimeMillis()
        duration = millis
        handler.post(step)
    }

    private val step = object : Runnable {
        override fun run() {
            val t = ((SystemClock.uptimeMillis() - started).toFloat() / duration).coerceIn(0f, 1f)
            gain = from + (target - from) * (t * t * (3f - 2f * t))
            pool.setVolume(stream, gain, gain)
            if (t < 1f) handler.postDelayed(this, 16L)
            else if (target == 0f) stop()
        }
    }

    override fun stop() {
        requested = false
        handler.removeCallbacks(step)
        if (stream != 0) pool.stop(stream)
        stream = 0
        gain = 0f
    }

    override fun release() {
        stop()
        pool.setOnLoadCompleteListener(null)
        pool.release()
    }
}
