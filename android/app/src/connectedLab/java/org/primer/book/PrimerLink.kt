package org.primer.book

import android.content.Intent
import android.content.IntentFilter
import android.os.Process
import primer.ButtonEvent

/** Wire adapter for contracts/primerlink-v2.json. Android owns wake, linking, physical
 * samples, confirmations and shutdown. Only the detector interprets their chronology.
 * No inference from version properties or the absence of an event.
 */
internal object PrimerLink {
    const val VERSION = 2
    const val MIN_API = 34
    const val BOOK = "org.primer.book"
    const val LAUNCHER = "com.android.launcher3"
    const val PERMISSION = "android.permission.DUMP"
    const val LINKED = "$BOOK.SIDE_KEY_V2"
    const val CLICK = "$BOOK.SIDE_CLICK"
    const val VOICE = "$BOOK.SIDE_VOICE"

    fun filter(api: Int, voice: Boolean) = IntentFilter(CLICK).apply {
        if (voice) addAction(VOICE)
        if (api >= MIN_API) addAction(LINKED)
    }

    // The registered receiver also requires DUMP. Stage 4 non-voice readers support
    // classified clicks on Android versions without the shared-identity API.
    fun accepts(action: String?, api: Int, uid: Int, voice: Boolean): Boolean {
        val system = api >= MIN_API && uid == Process.SYSTEM_UID
        return when (action) {
            LINKED -> system
            VOICE -> voice && system
            CLICK -> !voice || system
            else -> false
        }
    }

    fun event(intent: Intent, session: Long): ButtonEvent {
        require(intent.action == LINKED && intent.`package` == BOOK)
        return ButtonEvent.from(intent.getStringExtra("phase"),
            intent.getLongExtra("down", -1L), intent.getLongExtra("at", -1L), session,
            intent.getLongExtra("previousDown", Long.MIN_VALUE),
            intent.getLongExtra("continueUntil", Long.MIN_VALUE))
    }

    /** Changing protocol mid-visit requires a reset, never a merge of both streams. */
    class Sequence {
        private var linked: Boolean? = null
        fun accept(raw: Boolean): Boolean {
            if (linked != null && linked != raw) return false
            linked = raw
            return true
        }
        fun clear() { linked = null }
    }
}
