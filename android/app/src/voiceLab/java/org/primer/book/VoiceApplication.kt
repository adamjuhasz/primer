package org.primer.book

import android.app.Activity
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.primer.speech.DoubleHold
import org.primer.speech.LocalSpeech

/** Only this supervised APK has microphone permission and a recognizer. Main thread throughout. */
class VoiceApplication : ConnectedApplication() {
    private val handler = Handler(Looper.getMainLooper())
    private val speech by lazy { LocalSpeech(this) }
    private var capture: LocalSpeech.Input? = null
    private var hold: DoubleHold? = null
    private var book: BookActivity? = null
    private val expire = Runnable {
        val target = book
        val finalizing = hold?.finalizing == true
        cancelVoice()
        if (target != null && finalizing && target.activeReader()) feedback(target, "Try again")
    }
    private val clear = Runnable { book?.voiceCue(null); book = null }

    internal override val voiceEnabled get() = true

    // The existing shell-only status query can verify enrollment without opening the mic.
    internal override fun voiceStatus() = when {
        !speech.permitted() -> "voice=unavailable "
        speech.ready -> "voice=ready "
        else -> "voice=unloaded "
    }

    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        if (activity is BookActivity) speech.prepare()
    }

    internal override fun armVoice(activity: BookActivity, firstUp: Long) {
        val token = activity.voiceToken() ?: return
        hold = DoubleHold(firstUp, activity.activeSince, token)
        book = activity
    }

    private fun eligible(target: BookActivity, turn: DoubleHold) =
        book === target && hold === turn && turn.current(target.activeSince, target.voiceToken()) &&
            runCatching { lockedAndAwake() }.getOrDefault(false)

    internal override fun voiceEdge(activity: BookActivity, event: Intent) {
        val turn = hold ?: return
        if (!eligible(activity, turn)) {
            cancelVoice()
            return
        }
        val effect = turn.edge(event.getStringExtra("phase"), event.getLongExtra("first", -1),
            event.getLongExtra("down", -1), event.getLongExtra("at", -1), SystemClock.uptimeMillis(),
            coldStart = !speech.ready)
        handler.removeCallbacks(expire)
        when (effect) {
            DoubleHold.Effect.WAIT -> Unit
            DoubleHold.Effect.LISTEN -> {
                activity.voiceCue("Getting ready")
                capture = speech.listen(turn.deadline, { words ->
                    if (hold === turn) {
                        if (eligible(activity, turn)) activity.voiceCue(words.ifBlank { "Listening" })
                        else cancelVoice()
                    }
                }, { heard ->
                    if (hold === turn) {
                        val valid = eligible(activity, turn) && speech.permitted()
                        val direction = turn.accept(heard, SystemClock.uptimeMillis())
                        cancelVoice()
                        if (valid && direction != null && heard != null) {
                            activity.voiceTurn(turn.token, direction, heard)
                        } else if (valid) feedback(activity, "Try again")
                    }
                })
                if (capture == null) {
                    cancelVoice()
                    feedback(activity, if (speech.permitted()) "Try again" else "Mic unavailable")
                    return
                }
            }
            DoubleHold.Effect.FINALIZE -> {
                capture?.finish(event.getLongExtra("at", -1))
                activity.voiceCue("Thinking")
            }
            DoubleHold.Effect.DISCARD -> {
                cancelVoice()
                return
            }
        }
        handler.postAtTime(expire, turn.deadline)
    }

    private fun feedback(activity: BookActivity, message: String) {
        book = activity
        activity.voiceCue(message)
        handler.postDelayed(clear, 1400L)
    }

    override fun cancelVoice(): Boolean {
        val active = hold?.started == true
        handler.removeCallbacks(expire)
        handler.removeCallbacks(clear)
        hold?.discard()
        hold = null
        capture?.cancel()
        capture = null
        book?.voiceCue(null)
        book = null
        return active
    }
}
