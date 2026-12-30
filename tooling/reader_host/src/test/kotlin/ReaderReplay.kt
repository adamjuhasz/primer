package org.primer.book

/** Host only. Replay the same pure decision against its original inputs, never its effects. */
internal object ReaderReplay {
    fun verify(lines: List<String>): Int {
        require(lines.size in 1..ReaderDiagnostics.CAPACITY)
        var last = 0L
        var decisions = 0
        lines.forEachIndexed { index, line ->
            require(line.length in 1..128)
            val fields = line.removePrefix("Row: $index event=").split(':')
            require(fields.size in listOf(3, 5) && fields[0] == "v1")
            val time = fields[1].toLong()
            require(time.toString() == fields[1] && time >= last && (index > 0 || time == 0L))
            last = time
            if (fields.size == 3) {
                ReaderSignal.valueOf(fields[2])
            } else {
                val input = ReaderInput.valueOf(fields[2])
                val bits = fields[3]
                require(bits.matches(Regex("[01]{9}[012]")))
                fun bit(n: Int) = bits[n] == '1'
                val state = ReaderState(bit(0), bit(1), bit(2), bit(3), bit(4), bit(5), bit(6), bit(7),
                    bit(8), Pending.entries[bits[9].digitToInt()])
                val expected = ReaderAction.valueOf(fields[4])
                val result = ReaderInteractionController.decide(input, state)
                check(expected == result) { "event $index (+${time}ms) $input expected $expected, got $result" }
                decisions++
            }
        }
        return decisions
    }

    @JvmStatic fun main(args: Array<String>) {
        val bytes = System.`in`.readNBytes(16385)
        require(bytes.size <= 16384)
        val rows = bytes.toString(Charsets.US_ASCII).trimEnd('\r', '\n').lines()
        val count = verify(rows)
        println("Validated ${rows.size} events. Replayed $count decisions.")
    }
}
