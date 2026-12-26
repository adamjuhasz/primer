package primer.content

import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.zip.CRC32

// A single STORE-only ZIP dialect. Compare the directory against the local
// records byte for byte so a second reader cannot see a different archive.
internal class Archive(private val reader: RandomAccessFile) {
    private val directory = mutableListOf<ByteArray>()

    private fun readBytes(size: Int) = ByteArray(size).also { reader.readFully(it) }

    private fun buffer(size: Int) = ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN)

    fun read(name: String, limit: Int): ByteArray {
        val offset = reader.filePointer.toInt()
        val filename = name.toByteArray(Charsets.US_ASCII)
        val local = readBytes(30)
        val fields = ByteBuffer.wrap(local).order(ByteOrder.LITTLE_ENDIAN)
        checkPack(fields.int == 0x04034b50)
        checkPack(fields.short.toInt() == 20 && fields.long == 0x0021000000000000L)
        val crc = fields.int
        val size = fields.int
        checkPack(size in 1..limit && fields.int == size)
        checkPack(fields.short.toInt() == filename.size && fields.short.toInt() == 0)
        checkPack(readBytes(filename.size).contentEquals(filename))
        val data = readBytes(size)
        checkPack(CRC32().apply { update(data) }.value.toInt() == crc)
        directory.add(buffer(46 + filename.size)
            .putInt(0x02014b50).putShort(20).put(local, 4, 26)
            .putLong(0).putShort(0).putInt(offset).put(filename).array())
        return data
    }

    fun finish() {
        val start = reader.filePointer.toInt()
        for (record in directory) checkPack(readBytes(record.size).contentEquals(record))
        val size = reader.filePointer.toInt() - start
        val count = directory.size.toShort()
        val end = buffer(22).putInt(0x06054b50).putInt(0).putShort(count).putShort(count)
            .putInt(size).putInt(start).putShort(0).array()
        checkPack(readBytes(end.size).contentEquals(end) && reader.read() == -1)
    }
}
