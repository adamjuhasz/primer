package org.primer.book

import android.content.Intent
import android.content.IntentFilter
import android.os.Process
import primer.ButtonEvent

/** Wire adapter for contracts/primerlink-v{2,3}.json. Android owns wake, linking, physical
 * samples, confirmations and shutdown. Only the detector interprets their chronology.
 * No inference from version properties or the absence of an event.
 */
internal object PrimerLink {
    const val VERSION = 3
    const val MIN_API = 34
    const val BOOK = "org.primer.book"
    const val LAUNCHER = "com.android.launcher3"
    const val PERMISSION = "android.permission.DUMP"
    const val V2 = "$BOOK.SIDE_KEY_V2"
    const val V3 = "$BOOK.SIDE_KEY_V3"
    const val CLICK = "$BOOK.SIDE_CLICK"
    const val VOICE = "$BOOK.SIDE_VOICE"

    fun filter(api: Int, voice: Boolean) = IntentFilter(CLICK).apply {
        if (voice) addAction(VOICE)
        if (api >= MIN_API) {
            addAction(V2)
            addAction(V3)
        }
    }

    // The registered receiver also requires DUMP. Stage 4 non-voice readers support
    // classified clicks on Android versions without the shared-identity API.
    fun accepts(action: String?, api: Int, uid: Int, voice: Boolean): Boolean {
        val system = api >= MIN_API && uid == Process.SYSTEM_UID
        return when (action) {
            V2, V3 -> system
            VOICE -> voice && system
            CLICK -> !voice || system
            else -> false
        }
    }

    fun event(intent: Intent, session: Long): ButtonEvent {
        require((intent.action == V2 || intent.action == V3) && intent.`package` == BOOK)
        return ButtonEvent.from(intent.getStringExtra("phase"),
            intent.getLongExtra("down", -1L), intent.getLongExtra("at", -1L), session,
            intent.getLongExtra("previousDown", Long.MIN_VALUE),
            intent.getLongExtra("continueUntil", Long.MIN_VALUE))
    }

    // The firmware binding must come from an authenticated action. An older OS
    // still shuts down on a fresh hold even with the latest reader installed.
    enum class Protocol(val raw: Boolean, val speechTaps: Int) {
        CLASSIFIED(false, 1), LINKED(true, 1), DIRECT(true, 0)
    }

    /** Pin the wire version for a visit and the layout for a physical sequence.
     * Only Android can name a new sequence. Missing layout information is never
     * inferred from a timeout, a property, or a reader-side settings query. */
    class Sequence {
        private var wire: String? = null
        var protocol: Protocol? = null
            private set

        fun accept(intent: Intent): Boolean {
            val action = when (val value = intent.action) {
                CLICK, VOICE -> CLICK
                V2, V3 -> value
                else -> return false
            }
            if (wire != null && wire != action) return false
            val next = when (action) {
                CLICK -> Protocol.CLASSIFIED
                V2 -> Protocol.LINKED
                else -> when (intent.getStringExtra("layout")) {
                    "hold_to_talk" -> Protocol.DIRECT
                    "click_hold_to_talk" -> Protocol.LINKED
                    else -> return false
                }
            }
            if (action == V3 && protocol != next) {
                // Late cancellation and confirmation carry the old layout. The
                // detector checks their press IDs without reinterpreting a hold.
                when (intent.getStringExtra("phase")) {
                    "cancel", "confirm" -> return protocol != null
                    "down" -> if (intent.getLongExtra("previousDown", Long.MIN_VALUE) != -1L) return false
                    else -> return false
                }
            }
            wire = action
            protocol = next
            return true
        }

        fun clear() {
            wire = null
            protocol = null
        }
    }
}
