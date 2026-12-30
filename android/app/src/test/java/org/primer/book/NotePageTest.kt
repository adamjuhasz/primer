package org.primer.book

import kotlin.math.abs
import kotlin.math.hypot
import org.junit.Assert.*
import org.junit.Test

class NotePageTest {
    private val mesh = NotePage()
    private fun x(row: Int, column: Int) = mesh.points[2 * (row * (NotePage.COLUMNS + 1) + column)]
    private fun y(row: Int, column: Int) = mesh.points[2 * (row * (NotePage.COLUMNS + 1) + column) + 1]

    @Test fun flatAtStartAndBothFacesClearTheUpperLeftAtEnd() {
        mesh.project(0f)
        for (row in 0..NotePage.ROWS) for (column in 0..NotePage.COLUMNS) {
            assertEquals(480f * column / NotePage.COLUMNS, x(row, column), .001f)
            assertEquals(640f * row / NotePage.ROWS, y(row, column), .001f)
        }
        mesh.project(.98f)
        assertTrue(mesh.edge > 0f)
        mesh.project(1f)
        assertEquals(1f, mesh.flight, .00001f)
        assertTrue(mesh.edge < 0f)
        for (face in listOf(mesh.points, mesh.underside)) {
            for (i in face.indices step 2) {
                // The entire half-plane is offscreen, including triangles
                // between vertices on opposite sides of the top-left corner.
                assertTrue(face[i] * mesh.nx + face[i + 1] * mesh.ny < 0f)
            }
        }
    }

    @Test fun spineStaysFixedAndMeshNeverFoldsOverItself() {
        var bottom = Float.MAX_VALUE
        var tear = 480f
        for (step in 0..100) {
            mesh.project(step / 100f)
            assertTrue(mesh.edge <= bottom)
            bottom = mesh.edge
            assertTrue(mesh.tear <= tear)
            tear = mesh.tear
            for (column in 0..NotePage.COLUMNS) {
                if (480f * column / NotePage.COLUMNS <= mesh.tear && mesh.flight == 0f) {
                    assertEquals(0f, y(0, column), 0f)
                    assertEquals(480f * column / NotePage.COLUMNS, x(0, column), .001f)
                }
                for (row in 1..NotePage.ROWS) {
                    assertTrue(y(row, column) >= y(row - 1, column))
                    assertTrue(y(row, column) <= 640f)
                    if (column > 0) assertTrue(x(row, column) > x(row, column - 1))
                }
            }
        }
    }

    @Test fun noVertexMovesRightOrDownAndNoGapOpensAlongTheBinding() {
        mesh.project(0f)
        val previous = mesh.points.copyOf()
        val velocity = FloatArray(previous.size)
        for (step in 1..1000) {
            mesh.project(step / 1000f)
            for (col in 0..NotePage.COLUMNS) {
                val x = col * 480f / NotePage.COLUMNS
                // Both endpoints of every partially attached interval must
                // stay fixed, including the vertex just to the right of the cut.
                val attached = x - 480f / NotePage.COLUMNS <= mesh.tear && mesh.flight == 0f
                assertTrue(y(0, col) <= 0f)
                if (attached) {
                    assertEquals(x, x(0, col), 0f)
                    assertEquals(0f, y(0, col), 0f)
                } else if (x - mesh.tear > 21f || mesh.flight > .1f) {
                    assertTrue(x(0, col) < x)
                    assertTrue(y(0, col) < 0f)
                }
            }
            // Whichever face is visible, its material point is the one
            // farther along the pull. The hidden mesh collapses to the rim.
            for (i in previous.indices) {
                val coordinate = minOf(mesh.points[i], mesh.underside[i])
                val delta = coordinate - previous[i]
                assertTrue(delta in -2.3f..0.001f)
                // No velocity step when the paper detaches or a face flips.
                assertTrue(abs(delta - velocity[i]) < .035f)
                velocity[i] = delta
                previous[i] = coordinate
            }
        }
    }

    @Test fun onlyTheBottomRightCornerLiftsAtFirst() {
        mesh.project(.2f)
        assertEquals(480f, mesh.tear, 0f)
        assertEquals(0f, x(NotePage.ROWS, 0), .001f)
        assertEquals(640f, y(NotePage.ROWS, 0), .001f)
        assertTrue(x(NotePage.ROWS, NotePage.COLUMNS) < 480f)
        assertTrue(y(NotePage.ROWS, NotePage.COLUMNS) < 640f)
        for (column in 0..NotePage.COLUMNS) for (row in 0..NotePage.ROWS / 2) {
            assertEquals(480f * column / NotePage.COLUMNS, x(row, column), .001f)
            assertEquals(640f * row / NotePage.ROWS, y(row, column), .001f)
        }
    }

    @Test fun rollingPaperNeverStretchesAndTheFlatBackIsAnExactReflection() {
        val front = mesh.points
        val back = mesh.underside
        val stride = 2 * (NotePage.COLUMNS + 1)
        fun distance(i: Int, j: Int): Float {
            val dx = minOf(front[i], back[i]) - minOf(front[j], back[j])
            val dy = minOf(front[i + 1], back[i + 1]) - minOf(front[j + 1], back[j + 1])
            return hypot(dx, dy)
        }
        var reflected = 0
        for (step in 0..100) {
            mesh.project(step / 100f)
            assertEquals(1f, hypot(mesh.nx, mesh.ny), .00001f)
            for (row in 1..NotePage.ROWS) for (col in 1..NotePage.COLUMNS) {
                val i = row * stride + 2 * col
                assertTrue(distance(i, i - 2) <= 20.001f)
                assertTrue(distance(i, i - stride) <= 20.001f)
                val s = (col - 1) * 20f * mesh.nx + (row - 1) * 20f * mesh.ny
                if (s >= mesh.tangent + NotePage.RADIUS * (Math.PI - mesh.tilt)) {
                    val ux = back[i] - back[i - 2]
                    val uy = back[i + 1] - back[i - 1]
                    val vx = back[i] - back[i - stride]
                    val vy = back[i + 1] - back[i + 1 - stride]
                    assertEquals(20f, hypot(ux, uy), .001f)
                    assertEquals(20f, hypot(vx, vy), .001f)
                    // Negative signed area means the ink really is mirrored.
                    assertEquals(-400f, ux * vy - uy * vx, .02f)
                    reflected++
                }
            }
        }
        assertTrue(reflected > 0)
    }

    @Test fun drawBoundsContainBothFacesAndMotionCanBeScrubbedInEitherDirection() {
        for (step in 0..100) {
            val t = step / 100f
            mesh.project(t)
            for (row in 0..NotePage.ROWS) for (col in 0..NotePage.COLUMNS) {
                val i = 2 * (row * (NotePage.COLUMNS + 1) + col)
                if (col * 20f * mesh.nx + row * 20f * mesh.ny <= mesh.stationaryEdge) {
                    assertEquals(col * 20f, mesh.points[i], 0f)
                    assertEquals(row * 20f, mesh.points[i + 1], 0f)
                }
                val front = mesh.points[i] * mesh.nx + mesh.points[i + 1] * mesh.ny
                val back = mesh.underside[i] * mesh.nx + mesh.underside[i + 1] * mesh.ny
                assertEquals(mesh.edge, maxOf(front, back), .001f)
                if (!mesh.backVisible) assertEquals(mesh.edge, back, .001f)
            }
            val expectedFront = mesh.points.copyOf()
            val expectedBack = mesh.underside.copyOf()
            mesh.project(1f)
            mesh.project(t)
            assertArrayEquals(expectedFront, mesh.points, 0f)
            assertArrayEquals(expectedBack, mesh.underside, 0f)
        }
    }

    @Test fun reverseIsMirroredAndTheTearFollowsTheLiftedCorner() {
        mesh.project(.28f)
        val last = mesh.underside.lastIndex
        assertTrue(mesh.underside[last] < mesh.points[last])
        assertTrue(mesh.underside[last - 1] < mesh.points[last - 1])
        assertTrue(mesh.underside[last] < mesh.underside[last - 2 * (NotePage.COLUMNS + 1)])
        mesh.project(.55f)
        assertTrue(mesh.tear in 1f..479f)
        assertEquals(0f, y(0, 0), 0f)
        assertTrue(y(0, NotePage.COLUMNS) < 0f)
        mesh.project(.88f)
        assertEquals(0f, mesh.tear, 0f)
        assertTrue(y(0, 0) < 0f)
        assertTrue(y(0, NotePage.COLUMNS) < y(0, 0))
    }

    @Test fun onlyCurrentTurnCanSettleOnce() {
        var settled = 0
        val session = FlipSession<Any> { settled++ }
        val first = Any()
        val second = Any()
        session.start(first)
        session.cancel()
        session.finish(first)
        assertNull(session.active)
        assertEquals(0, settled)
        session.start(second)
        session.finish(first)
        assertSame(second, session.active)
        assertEquals(0, settled)
        session.finish(second)
        session.finish(second)
        assertNull(session.active)
        assertEquals(1, settled)
    }
}
