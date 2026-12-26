package primer.content

import java.io.IOException

// Sharp baseline, three components, 4:2:0, no metadata, one scan.
internal fun checkJpeg(data: ByteArray) {
    var cursor = 0
    fun byte(): Int {
        if (cursor >= data.size) throw IOException("Truncated JPEG")
        return data[cursor++].toInt() and 255
    }
    fun word() = byte() * 256 + byte()
    fun expect(vararg values: Int) {
        for (value in values) checkPack(byte() == value)
    }

    checkPack(word() == 0xffd8)
    for (table in 0..1) {
        checkPack(word() == 0xffdb && word() == 67 && byte() == table)
        repeat(64) { checkPack(byte() != 0) }
    }
    checkPack(word() == 0xffc0 && word() == 17 && byte() == 8)
    checkPack(word() == 640 && word() == 480)
    expect(3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1)
    val tables = mutableListOf<Huffman>()
    for (table in intArrayOf(0, 16, 1, 17)) {
        checkPack(word() == 0xffc4)
        val length = word()
        checkPack(byte() == table)
        var symbols = 0
        var available = 1
        val counts = IntArray(16) { byte() }
        for (count in counts) {
            available = available * 2 - count
            checkPack(available > 0)
            symbols += count
        }
        checkPack(symbols in 1..256 && length == 19 + symbols)
        val values = IntArray(symbols) { byte() }
        checkPack(values.toSet().size == symbols)
        for (value in values) {
            if (table < 16) checkPack(value <= 11)
            else checkPack(value == 0 || value == 0xf0 || value % 16 in 1..10)
        }
        tables.add(Huffman(counts, values))
    }
    checkPack(word() == 0xffda && word() == 12)
    expect(3, 1, 0, 2, 0x11, 3, 0x11, 0, 63, 0)
    val scan = Scan(data, cursor)
    repeat((480 / 16) * (640 / 16)) {
        repeat(4) { scan.block(tables[0], tables[1]) }
        repeat(2) { scan.block(tables[2], tables[3]) }
    }
    scan.finish()
}

// Image decoders may conceal premature EOF with blank blocks. Consume the
// baseline Huffman codes without reconstructing pixels or allocating a bitmap.
private class Huffman(private val counts: IntArray, private val values: IntArray) {
    fun symbol(scan: Scan): Int {
        var code = 0
        var index = 0
        for (count in counts) {
            code = code * 2 + scan.bit()
            if (code < count) return values[index + code]
            code -= count
            index += count
        }
        throw IOException("Invalid JPEG code")
    }
}

private class Scan(private val data: ByteArray, private var cursor: Int) {
    private var remaining = 0
    private var current = 0

    fun bit(): Int {
        if (remaining == 0) {
            checkPack(cursor < data.size)
            current = data[cursor++].toInt() and 255
            if (current == 255) checkPack(cursor < data.size && data[cursor++].toInt() == 0)
            remaining = 8
        }
        return (current shr --remaining) and 1
    }

    fun block(dc: Huffman, ac: Huffman) {
        repeat(dc.symbol(this)) { bit() }
        var coefficient = 1
        while (coefficient < 64) {
            val code = ac.symbol(this)
            if (code == 0) return
            coefficient += (code shr 4) + 1
            checkPack(coefficient <= 64)
            repeat(code and 15) { bit() }
        }
    }

    fun finish() {
        repeat(remaining) { checkPack(bit() == 1) }
        checkPack(cursor == data.size - 2 && data[cursor].toInt() == -1 && data[cursor + 1].toInt() == -39)
    }
}
