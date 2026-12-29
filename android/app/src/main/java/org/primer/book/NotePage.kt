package org.primer.book

import kotlin.math.PI
import kotlin.math.sin

/**
 * A paper corner rolled over a diagonal cylinder. Distances are in page pixels.
 * The cylinder advances toward the top left. Paper on its far side turns over
 * without stretching. The top binding releases from right to left.
 */
internal class NotePage {
    companion object {
        const val COLUMNS = 24
        const val ROWS = 32
        // Unit vector perpendicular to the crease, pointing at the lifted corner.
        const val NX = .4472136f
        const val NY = .8944272f
        private const val RADIUS = 36f
        private const val QUARTER = (PI / 2).toFloat() * RADIUS
        private const val DETACH = .75f
    }

    val points = FloatArray((COLUMNS + 1) * (ROWS + 1) * 2)
    val underside = FloatArray(points.size)
    // Walk the free edges from the top right, around the bottom, to the top left.
    val outline = IntArray(2 * ROWS + COLUMNS + 1) { i ->
        2 * when {
            i <= ROWS -> i * (COLUMNS + 1) + COLUMNS
            i <= ROWS + COLUMNS -> ROWS * (COLUMNS + 1) + COLUMNS - (i - ROWS)
            else -> (2 * ROWS + COLUMNS - i) * (COLUMNS + 1)
        }
    }

    var edge = 0f
        private set
    var lift = 0f
        private set
    var tear = 480f
        private set
    var flight = 0f
        private set

    fun project(progress: Float) {
        val t = progress.coerceIn(0f, 1f)
        val travel = 448f * (t / DETACH).coerceAtMost(1f)
        tear = 480f * (1f - ((t - .30f) / (DETACH - .30f)).coerceIn(0f, 1f))
        flight = ((t - DETACH) / (1f - DETACH)).coerceIn(0f, 1f)
        val fly = 670f * flight
        val tangent = 480f * NX + 640f * NY - travel
        edge = tangent + RADIUS - fly
        lift = (travel / (2 * QUARTER)).coerceAtMost(1f)
        for (col in 0..COLUMNS) {
            val x = 480f * col / COLUMNS
            // Zero displacement at and ahead of the fracture. Behind it the
            // released paper is pulled in the same direction as the corner.
            val released = .22f * (x - tear).coerceAtLeast(0f)
            for (row in 0..ROWS) {
                val i = 2 * (row * (COLUMNS + 1) + col)
                val y = 640f * row / ROWS
                val arc = x * NX + y * NY - tangent - released
                // Project arc length onto the screen. Collapse the invisible
                // half of either mesh onto the common rim, where its area is zero.
                val flat = arc <= 0f
                val behind = arc >= QUARTER
                val projected = when {
                    flat -> arc
                    arc >= 2 * QUARTER -> 2 * QUARTER - arc
                    else -> RADIUS * sin(arc / RADIUS)
                }
                val pull = released + fly
                val front = pull + (arc - if (behind) RADIUS else projected)
                val back = pull + (arc - if (behind) projected else RADIUS)
                points[i] = x - NX * front
                points[i + 1] = y - NY * front
                underside[i] = x - NX * back
                underside[i + 1] = y - NY * back
            }
        }
    }
}

/** A completion belongs to one turn. A stale animator must never settle its replacement. */
internal class FlipSession<T : Any>(private val settled: () -> Unit) {
    var active: T? = null
        private set

    fun start(owner: T) {
        check(active == null)
        active = owner
    }

    fun cancel() {
        active = null
    }

    fun finish(owner: T) {
        if (active !== owner) return
        active = null
        settled()
    }
}
