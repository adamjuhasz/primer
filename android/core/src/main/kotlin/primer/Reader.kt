package primer

enum class Mode { BOOT, FALLBACK, PAGE, END, ASLEEP }
sealed interface Event {
    data object Tap : Event
    data class Follow(val slot: Int) : Event
    data object WheelNext : Event
    data object WheelPrevious : Event
    data object Wake : Event
    data object SleepRequested : Event
    data object Resume : Event
    data object MemoryTrim : Event
    data class ClockAdvance(val ms: Long) : Event
    data class ImportCommitted(val count: Int, val position: Int = 0) : Event
    data class DecodeSucceeded(val index: Int) : Event
    data class DecodeFailed(val index: Int) : Event
}

data class Reader(
    val count: Int = 0, val index: Int = 0, val visible: Boolean = false,
    val ready: Boolean = false, val loaded: Boolean = false, val growing: Boolean = false,
    val now: Long = 0, val last: Long? = null, val debounceMs: Long = 100,
    val accepted: Long = 0, val coalesced: Long = 0, val trims: Long = 0
) {
    init { require(count >= 0 && (growing || count <= 100) && index in 0..count && debounceMs >= 0) }
    val mode get() = when {
        !visible -> Mode.ASLEEP
        !loaded -> Mode.BOOT
        count == 0 -> Mode.FALLBACK
        index == count -> Mode.END
        else -> Mode.PAGE
    }

    fun reduce(event: Event): Reader = when (event) {
        Event.Resume, Event.Wake -> copy(visible = true)
        Event.SleepRequested -> copy(visible = false)
        Event.MemoryTrim -> copy(trims = trims + 1)
        is Event.ClockAdvance -> copy(now = Math.addExact(now, event.ms.also { require(it >= 0) }))
        is Event.ImportCommitted -> copy(count = event.count, index = event.position,
            loaded = true, ready = false, last = null)
        is Event.DecodeFailed -> if (event.index == index && index < count)
            copy(count = 0, index = 0, ready = false) else this
        is Event.DecodeSucceeded -> if (event.index == index && index < count) copy(ready = true) else this
        else -> {
            val step = if (event == Event.WheelPrevious) -1 else 1
            val next = if (event is Event.Follow) {
                if (!growing || event.slot == index) -1 else event.slot
            } else index + step
            if (!visible || (growing && next == count) || next !in 0..count || (index < count && !ready) ||
                (last != null && now - last < debounceMs)) copy(coalesced = coalesced + 1)
            else copy(index = next, ready = false, last = now, accepted = accepted + 1)
        }
    }
}

/** Cancel the entire gesture after a second pointer, drift, duplicate DOWN or lifecycle change. */
class Pointer {
    private var tracking = false
    private var candidate: Int? = null
    fun down(id: Int) {
        candidate = if (tracking) null else id
        tracking = true
    }
    fun reject() { candidate = null }
    fun cancel() { reject(); tracking = false }
    fun up(id: Int): Boolean = (candidate == id).also { cancel() }
}
