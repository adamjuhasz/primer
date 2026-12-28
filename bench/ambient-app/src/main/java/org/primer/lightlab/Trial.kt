package org.primer.lightlab

internal const val CSV_HEADER = "ms,block,mode,signal,ua,uah,mv,temp,plug,level,thermal"
internal const val PERIOD_MS = 20_000L
internal const val ARM_MS = 180_000L
internal const val PROBE = -3
internal const val PROBE_MS = 8_000L

internal enum class Phase(val instruction: String, val preview: String, val camera: Boolean = false) {
    WARM("Keep the device still", "Warm up"),
    STATIC("Remove hand and hold still", "Remove hand · Hold still"),
    DARK("Shade with your hand", "Shade with your hand", true),
    ROOM("Move to room light", "Room light · No hand", true),
    BRIGHT("Use bright indirect light", "Bright indirect light", true)
}

internal val schedule = listOf(Phase.WARM, Phase.STATIC, Phase.DARK, Phase.ROOM, Phase.BRIGHT,
    Phase.STATIC, Phase.BRIGHT, Phase.ROOM, Phase.DARK, Phase.STATIC)

/** The CSV keeps the whole phase. Score the second half with --settle-ms 10000. */
internal data class Prompt(val title: String, val seconds: Int, val instruction: String)

internal fun prompt(block: Int, seconds: Int): Prompt {
    if (block == PROBE) return Prompt("Checking meter", seconds, "Leave USB connected")
    if (block == -1) return Prompt("Unplug USB", seconds, "Start when unplugged")
    val phase = schedule[block]
    val header = "${block + 1} / ${schedule.size}    ${phase.name}"
    if (phase == Phase.WARM) return Prompt(header, seconds, phase.instruction)
    if (seconds > 10) return Prompt("$header   ·   SET UP", seconds - 10, phase.instruction)
    val instruction = if (phase == Phase.DARK) "Keep your hand in place" else "Keep the device still"
    return Prompt("$header   ·   HOLD", seconds, instruction)
}

/** Only fixed, operator-safe reasons are displayed. Do not expose framework exception text. */
internal class TrialFailure(val reason: String) : IllegalStateException(reason)

internal data class Gauge(val ua: Int, val uah: Int, val mv: Int, val temp: Int,
                          val plug: Int, val level: Int, val thermal: Int) {
    fun safe() = plug >= 0 && level in 30..100 && temp in 50..405 && thermal in 0..1 &&
        mv in 3000..4800 && ua in -10_000_000..10_000_000
}

internal class Trial(private val armedAt: Long, private val checkFirst: Boolean = false) {
    private val data = StringBuilder("$CSV_HEADER\n")
    private var start = -1L
    private var last = -1L
    private var matches = 0
    var block = -1
        private set
    val phase get() = schedule.getOrNull(block)
    val camera get() = block == PROBE || phase?.camera == true
    val complete get() = block == schedule.size

    fun remaining(now: Long) = when {
        block == PROBE -> armedAt + PROBE_MS - now
        block < 0 -> armedAt + ARM_MS - now
        else -> start + (block + 1) * PERIOD_MS - now
    }

    fun tick(now: Long, gauge: Gauge, signal: Double?) {
        check(!complete && now >= armedAt && now > last)
        if (!gauge.safe()) throw TrialFailure("Battery or thermal limit")
        // Check the entire optical path while the host can still diagnose a
        // failure. Discard these samples, including the cold ISP startup.
        if (checkFirst && matches < 3) {
            if (gauge.plug == 0) throw TrialFailure("Reconnect USB and restart")
            if (now - armedAt >= PROBE_MS) throw TrialFailure("Meter check timed out")
            if (block == PROBE && signal != null) {
                check(signal.isFinite() && signal >= 0)
                matches++
            }
            block = if (matches == 3) -1 else PROBE
            return
        }
        if (start == -1L) {
            if (now - armedAt > ARM_MS) throw TrialFailure("Unplug timeout")
            if (gauge.plug != 0) return
            start = now
        } else if (now - last > 1000L) throw TrialFailure("Gauge sampling stalled")
        if (gauge.plug != 0) throw TrialFailure("USB reconnected")
        last = now
        val ms = now - start
        val next = (ms / PERIOD_MS).toInt()
        val fresh = next == block
        block = next
        if (complete) return
        val mode = checkNotNull(phase)
        if (mode != Phase.WARM && gauge.ua > 0) throw TrialFailure("Charging current")
        val light = signal?.takeIf { fresh && mode.camera }
        check(light == null || light.isFinite() && light >= 0)
        with(gauge) {
            data.append("$ms,$block,${mode.name.lowercase()},${light ?: ""},$ua,$uah,$mv,$temp,$plug,$level,$thermal\n")
        }
        check(data.length <= 1024 * 1024)
    }

    fun result(): String {
        check(complete)
        return data.toString()
    }
}

/** Only the diagnostic HAL's single luma code enters the calculation. */
internal fun relativeLight(y: Int, iso: Int, exposureNs: Long): Double {
    require(y in 16..235 && iso > 0 && exposureNs > 0)
    return (y - 16) * 1_000_000_000.0 / (iso * exposureNs.toDouble())
}
