package org.primer.book

import android.content.Intent
import android.content.IntentFilter
import android.os.Process
import primer.ButtonEvent
import primer.ButtonGestureDetector.Configuration

/** Wire adapter for contracts/primerlink-v{2,3,4}.json. Android owns wake, linking, physical
 * samples, confirmations and shutdown. Only the detector interprets their chronology.
 * No inference from version properties or the absence of an event.
 */
internal object PrimerLink {
    const val VERSION = 4
    const val MIN_API = 34
    const val BOOK = "org.primer.book"
    const val LAUNCHER = "com.android.launcher3"
    const val PERMISSION = "android.permission.DUMP"
    const val V2 = "$BOOK.SIDE_KEY_V2"
    const val V3 = "$BOOK.SIDE_KEY_V3"
    const val V4 = "$BOOK.SIDE_KEY_V4"
    const val CLICK = "$BOOK.SIDE_CLICK"
    const val VOICE = "$BOOK.SIDE_VOICE"

    fun filter(api: Int, voice: Boolean) = IntentFilter(CLICK).apply {
        if (voice) addAction(VOICE)
        if (api >= MIN_API) {
            addAction(V2)
            addAction(V3)
            addAction(V4)
        }
    }

    // The registered receiver also requires DUMP. Stage 4 non-voice readers support
    // classified clicks on Android versions without the shared-identity API.
    fun accepts(action: String?, api: Int, uid: Int, voice: Boolean): Boolean {
        val system = api >= MIN_API && uid == Process.SYSTEM_UID
        return when (action) {
            V2, V3, V4 -> system
            VOICE -> voice && system
            CLICK -> !voice || system
            else -> false
        }
    }

    fun event(intent: Intent, session: Long): ButtonEvent {
        require(isRaw(intent.action) && intent.`package` == BOOK)
        return ButtonEvent.from(intent.getStringExtra("phase"),
            intent.getLongExtra("down", -1L), intent.getLongExtra("at", -1L), session,
            intent.getLongExtra("previousDown", Long.MIN_VALUE),
            intent.getLongExtra("continueUntil", Long.MIN_VALUE))
    }

    fun isRaw(action: String?) = action == V2 || action == V3 || action == V4

    // Retain the full canonical policy for equality, including Android-only fields.
    class Protocol private constructor(
        val raw: Boolean,
        val speechTaps: Int,
        val timing: Configuration = Configuration(),
        private val reservedClicks: Int = 0,
        private val policy: String? = null
    ) {
        fun reserved(count: Int) = reservedClicks != 0 && count == reservedClicks

        companion object {
            val CLASSIFIED = Protocol(false, 1)
            val LINKED = Protocol(true, 1)
            val DIRECT = Protocol(true, 0)

            // Wire order and inclusive limits in contracts/primerlink-v4.json.
            private val limits = listOf(
                100..700, 100..1000, 10..200, 100..600, 100..500,
                200..1500, 300..1500, 3000..30000, 500..15000, 0..3000,
                100..600, 1000..4000, 300..2000, 1..3, 1..3, 0..3, 0..3
            )

            fun parse(value: String?, current: Protocol? = null): Protocol? {
                if (value == null || value.length > 100) return null
                if (value == current?.policy) return current
                val parts = value.split(',')
                if (parts.size != limits.size) return null
                val fields = parts.mapIndexed { i, part ->
                    val n = part.toIntOrNull() ?: return null
                    if (part != n.toString() || n !in limits[i]) return null
                    n
                }
                val (click, _, guard, limit, dispatch) = fields
                val first = fields[5]
                val sample = fields[6]
                val veryLong = fields[8]
                val delivery = fields[10]
                val lease = fields[11]
                val expiry = fields[12]
                val speech = fields[13]
                val power = fields[14]
                val sleep = fields[15]
                val consume = fields[16]
                // Claiming a shorter click prefix would make a longer assignment unreachable.
                val reserved = maxOf(sleep, consume)
                if (first <= click || veryLong <= first || dispatch > delivery || limit <= guard ||
                    expiry <= limit + delivery || lease <= maxOf(first, sample) + delivery ||
                    speech == power || (sleep != 0 && consume != 0) ||
                    (reserved != 0 && reserved < maxOf(speech, power))) return null
                val timing = Configuration(
                    firstSampleMs = first.toLong(), longPressTimeout = first.toLong(),
                    veryLongPressTimeout = veryLong.toLong(), quietMs = fields[9].toLong(),
                    deliveryMs = delivery.toLong(), leaseMs = lease.toLong(), confirmExpiryMs = expiry.toLong()
                )
                return Protocol(true, speech - 1, timing, reserved, value)
            }
        }
    }

    /** Pin the wire version for a visit and the policy for a physical sequence.
     * Only Android can name a new sequence. Missing settings are never
     * inferred from a timeout, a property, or a reader-side settings query. */
    class Sequence {
        private var wire: String? = null
        private var latestDown = -1L
        var protocol: Protocol? = null
            private set

        fun accept(intent: Intent): Boolean {
            val action = when (val value = intent.action) {
                CLICK, VOICE -> CLICK
                V2, V3, V4 -> value
                else -> return false
            }
            if (wire != null && wire != action) return false
            val next = when (action) {
                CLICK -> Protocol.CLASSIFIED
                V2 -> Protocol.LINKED
                V4 -> Protocol.parse(intent.getStringExtra("policy"), protocol) ?: return false
                else -> when (intent.getStringExtra("layout")) {
                    "hold_to_talk" -> Protocol.DIRECT
                    "click_hold_to_talk" -> Protocol.LINKED
                    else -> return false
                }
            }
            if ((action == V3 || action == V4) && protocol != next) {
                // Late cancellation and confirmation carry the old policy. The
                // detector checks their press IDs without reinterpreting a hold.
                when (intent.getStringExtra("phase")) {
                    "cancel" -> return action == V4 || protocol != null
                    "confirm" -> return protocol != null &&
                        (action == V3 || intent.getLongExtra("down", -1L) < latestDown)
                    "down" -> if (intent.getLongExtra("previousDown", Long.MIN_VALUE) != -1L) return false
                    else -> return false
                }
            }
            if (action == V4 && intent.getStringExtra("phase") == "down") {
                latestDown = maxOf(latestDown, intent.getLongExtra("down", -1L))
            }
            wire = action
            protocol = next
            return true
        }

        fun clear() {
            wire = null
            latestDown = -1L
            protocol = null
        }
    }
}
