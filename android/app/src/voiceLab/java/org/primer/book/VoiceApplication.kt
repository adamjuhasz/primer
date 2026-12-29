package org.primer.book

import android.app.Activity
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.primer.speech.DoubleHold
import org.primer.speech.LocalSpeech
import org.primer.speech.RawPresses
import org.primer.speech.SecondPress

/** Only this supervised APK has microphone permission and a recognizer. Main thread throughout. */
class VoiceApplication : ConnectedApplication() {
    private val handler = Handler(Looper.getMainLooper())
    private val speech by lazy { LocalSpeech(this) }
    private var capture: LocalSpeech.Input? = null
    private var hold: DoubleHold? = null
    private var book: BookActivity? = null
    private val presses = RawPresses()
    private val secondPress = SecondPress()
    private var rawHold = false
    private val tapExpired = Runnable {
        val target = book
        val turn = hold
        if (target != null && turn != null && turn.tapped && !turn.finalizing) {
            cancelVoice()
            if (target.activeReader()) feedback(target, "Try again")
        }
    }
    private val expire = Runnable {
        val target = book
        val turn = hold
        val finalizing = turn?.finalizing == true
        val tapped = turn?.tapped == true && target != null && eligible(target, turn)
        cancelVoice()
        if (target != null && turn != null && finalizing && target.activeReader()) {
            if (tapped) target.voiceTapFallback(turn.token) else feedback(target, "Try again")
        }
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

    internal override fun armVoice(activity: BookActivity, firstUp: Long, raw: Boolean) {
        val token = activity.voiceToken() ?: return
        rawHold = raw
        hold = DoubleHold(firstUp, activity.activeSince, token, raw)
        book = activity
    }

    private fun eligible(target: BookActivity, turn: DoubleHold) =
        book === target && hold === turn && turn.current(target.activeSince, target.voiceToken()) &&
            runCatching { lockedAndAwake() }.getOrDefault(false)

    // Stage 5 sends physical edges only. The reader owns gesture timing and
    // rejects events that outlive the activity or the authenticated press.
    internal override fun rawKey(activity: BookActivity, event: Intent) {
        val phase = event.getStringExtra("phase")
        val down = event.getLongExtra("down", -1)
        val at = event.getLongExtra("at", -1)
        val session = activity.activeSince
        val events = presses.edge(phase, down, at, SystemClock.uptimeMillis(), session)
        if (phase == "cancel") {
            clearRawKeys()
            button(activity, "cancel", -1, down, at, true)
            return
        }
        for (edge in events) {
            button(activity, edge.phase, edge.first, edge.down, edge.at, true)
        }
    }

    internal override fun clearRawKeys() {
        presses.reset()
        secondPress.reset()
    }

    internal override fun voiceEdge(activity: BookActivity, phase: String, first: Long, down: Long, at: Long, raw: Boolean) {
        secondPress.edge(phase, down, at, raw)
        if (phase == "click") return
        val turn = hold ?: return
        if (raw != rawHold || !eligible(activity, turn)) {
            cancelVoice()
            return
        }
        val effect = turn.edge(phase, first, down, at, SystemClock.uptimeMillis(), coldStart = !speech.ready)
        handler.removeCallbacks(expire)
        when (effect) {
            DoubleHold.Effect.WAIT -> Unit
            DoubleHold.Effect.LISTEN -> {
                activity.voiceCue("Getting ready")
                val preview: (String) -> Unit = { words ->
                    if (hold === turn) {
                        if (eligible(activity, turn)) activity.voiceCue(words.ifBlank { "Listening" })
                        else cancelVoice()
                    }
                }
                val complete: (String?) -> Unit = { heard ->
                    if (hold === turn) {
                        val valid = eligible(activity, turn) && speech.permitted()
                        val tapped = turn.tapped && turn.finalizing
                        val direction = turn.accept(heard, SystemClock.uptimeMillis())
                        cancelVoice()
                        if (valid && direction != null && heard != null) {
                            activity.voiceTurn(turn.token, direction, heard)
                        } else if (valid && tapped) activity.voiceTapFallback(turn.token)
                        else if (valid) feedback(activity, "Try again")
                    }
                }
                capture = if (raw) speech.listen({ turn.deadline }, preview, complete)
                    else speech.listen(turn.deadline, preview, complete)
                if (capture != null && raw) activity.window.decorView.keepScreenOn = true
                if (capture == null) {
                    cancelVoice()
                    feedback(activity, if (speech.permitted()) "Try again" else "Mic unavailable")
                    return
                }
            }
            DoubleHold.Effect.FINALIZE -> {
                handler.removeCallbacks(tapExpired)
                if (raw) activity.window.decorView.keepScreenOn = false
                capture?.finish(at)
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

    override fun deferVoiceTap(at: Long): Boolean {
        val turn = hold ?: return secondPress.contains(at)
        val first = !turn.tapped
        if (!turn.deferTap(at, SystemClock.uptimeMillis())) return false
        if (!turn.started) {
            val target = book
            cancelVoice()
            if (target != null && target.activeReader()) feedback(target, "Try again")
            return true
        }
        if (first && !turn.finalizing) handler.postAtTime(tapExpired, turn.tapDeadline)
        return true
    }

    override fun cancelVoice(): Boolean {
        val active = hold?.let { it.started && !it.finalizing } == true
        handler.removeCallbacks(tapExpired)
        if (rawHold) book?.window?.decorView?.keepScreenOn = false
        rawHold = false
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
