package org.primer.book

import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/**
 * Project a top-bound sheet along its pull direction. In cross-section the
 * paper is flat up to the tear, tilts toward the viewer, then rolls around
 * a cylinder and doubles back. All distances along the paper are arc lengths.
 * The curl keeps rolling after the last attachment clears the top left.
 */
internal class NotePage {
    companion object {
        const val COLUMNS = 24
        const val ROWS = 32
        // Final (and gradient reference) direction, from the spine to the corner.
        const val NX = .4472136f
        const val NY = 2f * NX
        private const val CELL = 20f
        const val RADIUS = 42f
        const val BEND = 24f // soften the bend where paper leaves the binding
        private const val SPAN = 285f // sheet between the tear and the rolling curl
        private const val TRAVEL = 727f // rim clears the viewport by 6px at the end
        private const val FLIGHT = TRAVEL + SPAN - (480f - CELL) * NX - 640f * NY
        private const val HALF_TURN = PI.toFloat()
    }

    val points = FloatArray((COLUMNS + 1) * (ROWS + 1) * 2)
    val underside = FloatArray(points.size)
    // The top edge also curls during flight. Both masks need its full contour.
    val outline = IntArray(2 * (ROWS + COLUMNS) + 1) { i ->
        2 * when {
            i <= ROWS -> i * (COLUMNS + 1) + COLUMNS
            i <= ROWS + COLUMNS -> ROWS * (COLUMNS + 1) + COLUMNS - (i - ROWS)
            i <= 2 * ROWS + COLUMNS -> (2 * ROWS + COLUMNS - i) * (COLUMNS + 1)
            else -> i - 2 * ROWS - COLUMNS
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

    var backVisible = false
        private set
    // The front still covers all pixels with x*nx + y*ny below this value.
    var stationaryEdge = 0f
        private set

    var nx = NX
        private set
    var ny = NY
        private set
    var tangent = 0f
        private set
    var hinge = 0f
        private set
    var tilt = 0f
        private set
    var shortening = 0f
        private set

    /** Linear time, in either direction. The shader needs just this pose. */
    fun pose(progress: Float) {
        val t = progress.coerceIn(0f, 1f)
        // Slow as tension builds, then accelerate as the last fibers give way.
        val travel = t * (TRAVEL + (1f - t) * (122f - 320f * t))
        // The curl unwinds from ~35 degrees to 26.6 as the lifted corner
        // pulls the whole sheet up. Rotate the unit normal, not the image.
        val unwind = ((.67f - t) / .59f).coerceIn(0f, 1f)
        val angle = .15f * unwind * unwind * (3f - 2f * unwind)
        val c = cos(angle)
        val s = sin(angle)
        nx = NX * c + NY * s
        ny = NY * c - NX * s
        tangent = 480f * nx + 640f * ny - travel
        hinge = tangent - SPAN
        // Leave one cell of slack after the cut. Otherwise linear interpolation
        // to a moving vertex would tug the still-bound part of its top segment.
        val cut = hinge - CELL * nx
        tear = (cut / nx).coerceIn(0f, 480f)
        flight = (-cut / FLIGHT).coerceIn(0f, 1f)
        lift = .5f * (1f - cos((travel / RADIUS).coerceAtMost(HALF_TURN)))

        // Pick up just the corner first. As the sheet rises its tilted section
        // foreshortens by 1-cos(angle), starting with zero slope at the hinge.
        val rise = ((t - .20f) / .51f).coerceIn(0f, 1f)
        tilt = .78f * rise * rise * (3f - 2f * rise)
        shortening = 1f - cos(tilt)
        edge = tangent - shortening * (SPAN - BEND / 2) + RADIUS * (1f - sin(tilt))
        backVisible = travel > RADIUS * (HALF_TURN / 2 - tilt)
        // Include triangles that straddle the first moving diagonal.
        stationaryEdge = (if (tilt == 0f) tangent else hinge) - CELL * (nx + ny)
    }

    /** Forward projection for Canvas. No integration or per-frame allocations. */
    fun project(progress: Float) {
        pose(progress)
        val turnLength = RADIUS * (HALF_TURN - tilt)
        val crest = RADIUS * (HALF_TURN / 2 - tilt)
        var i = 0
        for (row in 0..ROWS) {
            val y = CELL * row
            for (col in 0..COLUMNS) {
                val x = CELL * col
                val s = x * nx + y * ny
                val arc = s - tangent
                val rim = s - edge
                // Collapse each hidden face onto the common rim.
                var front = rim
                var back = rim
                when {
                    arc <= 0f -> {
                        val released = s - hinge
                        front = when {
                            released <= 0f -> 0f
                            released < BEND -> shortening * released * released / (2f * BEND)
                            else -> shortening * (released - BEND / 2)
                        }
                    }
                    // Straight paper beyond the roll is a reflection, without stretch.
                    arc >= turnLength -> back = rim + RADIUS + (arc - turnLength)
                    else -> {
                        val pull = rim + RADIUS * (1f - sin(tilt + arc / RADIUS))
                        if (arc < crest) front = pull.coerceAtLeast(0f) else back = pull
                    }
                }
                points[i] = x - nx * front
                points[i + 1] = y - ny * front
                underside[i] = x - nx * back
                underside[i + 1] = y - ny * back
                i += 2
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
