package org.primer.illustrations

internal data class SheetLayout(val columns: Int = 2, val rows: Int = 2) {
    init {
        require((columns == 2 && rows == 2) || (columns in 3..4 && rows == 4))
    }

    val cells = columns * rows
    val sheetsPerBatch = if (cells == 4) 2 else 1
    val batchSize = cells * sheetsPerBatch
    val aspectRatio = if (columns == 3) "9:16" else "3:4"

    companion object {
        val DEFAULT = SheetLayout()
    }

    fun checkDimensions(width: Int, height: Int) {
        require(width in columns * 320..4096 && height in rows * 320..4096)
        require(width * height <= 12_000_000 && width.toDouble() / height in 0.45..1.6)
    }

    // Divide at proportional boundaries so odd dimensions never shift a later panel.
    fun crop(index: Int, width: Int, height: Int): SheetCrop {
        checkDimensions(width, height)
        require(index in 0 until cells)
        val x = index % columns
        val y = index / columns
        val left = x * width / columns
        val top = y * height / rows
        val cellWidth = (x + 1) * width / columns - left
        val cellHeight = (y + 1) * height / rows - top
        val units = minOf(cellWidth / 3, cellHeight / 4)
        val cropLeft = left + (cellWidth - 3 * units) / 2
        val cropTop = top + (cellHeight - 4 * units) / 2
        return SheetCrop(cropLeft, cropTop, cropLeft + 3 * units, cropTop + 4 * units)
    }
}

internal data class SheetCrop(val left: Int, val top: Int, val right: Int, val bottom: Int)
