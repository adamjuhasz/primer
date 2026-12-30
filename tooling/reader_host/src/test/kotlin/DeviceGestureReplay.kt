package org.primer.book

import android.content.Intent
import android.os.Parcel
import primer.ButtonGestureDetector

/**
 * Standalone ART/Robolectric smoke test. Uses the reader's actual parser and
 * callbacks with a fake clock. No receiver, broadcasts, microphone or storage.
 */
object DeviceGestureReplay {
    private class Clock : ButtonGestureDetector.Scheduler {
        var now = 0L
        var pending: Runnable? = null
        override fun uptimeMillis() = now
        override fun postAtTime(task: Runnable, uptimeMillis: Long) {
            check(pending == null && uptimeMillis > now)
            pending = task
        }
        override fun removeCallbacks(task: Runnable) {
            if (pending == task) pending = null
        }
    }

    private fun roundTrip(intent: Intent): Intent {
        val parcel = Parcel.obtain()
        try {
            intent.writeToParcel(parcel, 0)
            parcel.setDataPosition(0)
            return Intent.CREATOR.createFromParcel(parcel)
        } finally {
            parcel.recycle()
        }
    }

    @JvmStatic fun main(args: Array<String>) {
        val clock = Clock()
        val sequence = PrimerLink.Sequence()
        val actions = mutableListOf<String>()
        val gestures = ReaderButtonGestures(clock, preparePage = { { error("Unexpected page") } },
            newStory = { actions.add("reset") },
            voice = { phase, _, _ -> if (phase != "click" && phase != "down") actions.add(phase) },
            cancelSpeech = { actions.add("cancel") }, protocol = { checkNotNull(sequence.protocol) })
        check(args.size in 1..64)
        for (row in args) {
            require(row.length <= 200)
            val fields = row.split(':')
            check(fields.size == 6)
            val intent = roundTrip(Intent(PrimerLink.V4).setPackage(PrimerLink.BOOK)
                .putExtra("phase", fields[0]).putExtra("down", fields[1].toLong())
                .putExtra("at", fields[2].toLong()).putExtra("previousDown", fields[3].toLong())
                .putExtra("continueUntil", fields[4].toLong()).putExtra("policy", fields[5]))
            check(sequence.accept(intent))
            val event = PrimerLink.event(intent, 1)
            check(event.eventTime >= clock.now)
            clock.now = event.eventTime
            gestures.detector.onButtonEvent(event)
        }
        check(clock.pending == null && clock.now == 6450L)
        check(actions == listOf("cancel", "reset", "start", "finish", "cancel"))
        println("PASS V4 parcel replay: " + actions.joinToString(","))
    }
}
