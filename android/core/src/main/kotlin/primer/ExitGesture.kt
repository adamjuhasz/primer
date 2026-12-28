package primer

import kotlin.math.abs
import kotlin.math.max

/** Two independent strokes in the reader's 480 x 640 coordinate space. */
class ExitGesture {
    companion object {
        const val START = 94f
        const val END = 386f
        const val Y = 510f
        const val TIMEOUT = 8000L
    }

    var visible = false
        private set
    var progress = 0f
        private set
    private var pointer = -1
    private var began = 0L
    private var expires = 0L
    private var x0 = 0f
    private var y0 = 0f
    private var peak = 0f

    fun cancel() {
        visible = false
        pointer = -1
        progress = 0f
    }

    fun down(id: Int, x: Float, y: Float, now: Long) {
        if (pointer >= 0 || (visible && (now >= expires || abs(x - START) > 56 || abs(y - Y) > 59))) {
            cancel()
            return
        }
        if (!visible && x > 105f) return
        pointer = id
        x0 = x
        y0 = y
        peak = x
        began = now
    }

    fun move(id: Int, x: Float, y: Float, now: Long) {
        if (pointer < 0) return
        if (pointer != id || !x.isFinite() || !y.isFinite() || now < began ||
            (if (visible) now >= expires || abs(y - Y) > 112f
             else now - began > 2500 || abs(y - y0) > 192f || peak - x > 84f)) {
            cancel()
            return
        }
        peak = max(peak, x)
        if (visible) progress = ((x - x0) / (END - START)).coerceIn(0f, 1f)
    }

    fun up(id: Int, x: Float, y: Float, now: Long): Boolean {
        move(id, x, y, now)
        if (pointer < 0) return false
        pointer = -1
        if (visible) {
            val finished = progress >= .84f && x >= END - 45f
            progress = 0f
            if (finished) cancel()
            return finished
        }
        if (x >= 375f && x - x0 >= 346f && now - began >= 75) {
            visible = true
            expires = now + TIMEOUT
        }
        return false
    }
}
