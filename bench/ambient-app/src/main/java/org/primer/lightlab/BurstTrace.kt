package org.primer.lightlab

internal object BurstPlan {
    const val WARM = 30_000L
    const val CYCLE = 300_000L
    const val COUNT = 5
    const val DURATION = WARM + COUNT * CYCLE
    const val ON = 2_000L
    const val SAMPLE = 100L
    fun at(block: Int): Long {
        require(block in 1..COUNT)
        return WARM + CYCLE * (block - 1) + CYCLE / 2
    }
    fun block(ms: Long) = if (ms < WARM) 0 else minOf(COUNT, ((ms - WARM) / CYCLE).toInt() + 1)
    // Mark five windows in the countdown. Only the middle one shows a warning and opens the camera.
    fun mode(ms: Long): String = when {
        ms < WARM -> "warm"
        ms % 60_000 >= ON -> "idle"
        (ms - WARM) % CYCLE in (CYCLE / 2) until (CYCLE / 2 + ON) -> "burst"
        else -> "sham"
    }
}

internal data class BurstFiles(val readings: String, val events: String)

/** Gauge and camera callbacks use separate loopers. Only numeric data crosses this boundary. */
internal class BurstTrace {
    private val data = StringBuilder(1_048_576).append(CSV_HEADER).append('\n')
    private val events = StringBuilder("ms,block,event\n")
    private val steps = listOf("request", "opened", "first", "close", "closed")
    private var eventIndex = 0
    private var lastEvent = -1L
    private var last = -1L
    private var latest: Double? = null

    @Synchronized fun event(ms: Long, block: Int, event: String) {
        check(ms >= lastEvent && block == eventIndex / steps.size + 1 && event == steps[eventIndex % steps.size])
        val lag = ms - BurstPlan.at(block)
        check(when (event) {
            "request" -> lag in 0..500
            "opened", "first" -> lag in 0 until BurstPlan.ON
            "close" -> lag in BurstPlan.ON..(BurstPlan.ON + 800)
            "closed" -> lag in BurstPlan.ON..(BurstPlan.ON + 5_000)
            else -> false
        })
        events.append(ms).append(',').append(block).append(',').append(event).append('\n')
        latest = null
        eventIndex++
        lastEvent = ms
    }

    @Synchronized fun light(value: Double) {
        check(eventIndex % steps.size in 2..3 && value.isFinite() && value >= 0)
        latest = value
    }

    @Synchronized fun hasClosed(block: Int) = eventIndex == block * steps.size

    @Synchronized fun sample(ms: Long, gauge: Gauge) {
        if (!gauge.safe()) throw TrialFailure("Battery or thermal limit")
        if (gauge.plug != 0) throw TrialFailure("USB reconnected")
        if (ms >= BurstPlan.WARM && gauge.ua > 0) throw TrialFailure("Charging current")
        if (last == -1L) check(ms == 0L)
        else if (ms - last !in 1..1000) throw TrialFailure("Gauge sampling stalled")
        check(last < BurstPlan.DURATION && ms <= BurstPlan.DURATION + 1000)
        last = ms
        val block = BurstPlan.block(ms)
        val mode = BurstPlan.mode(ms)
        val signal = if (mode == "burst" && ms >= lastEvent) latest else null
        if (signal != null) {
            if (eventIndex % steps.size == 2) event(ms, block, "first")
            latest = null
        }
        with(gauge) {
            data.append(ms).append(',').append(block).append(',').append(mode).append(',')
            if (signal != null) data.append(signal)
            data.append(',').append(ua).append(',').append(uah).append(',').append(mv).append(',')
                .append(temp).append(',').append(plug).append(',').append(level).append(',').append(thermal).append('\n')
        }
        check(data.length <= 1536 * 1024)
    }

    @Synchronized fun finish(): BurstFiles {
        check(last >= BurstPlan.DURATION && hasClosed(BurstPlan.COUNT))
        return BurstFiles(data.toString(), events.toString())
    }
}
