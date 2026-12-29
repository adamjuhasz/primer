package org.primer.book

import org.junit.Assert.*
import org.junit.Test

class NotePageTest {
    private val mesh = NotePage()
    private fun x(row: Int, column: Int) = mesh.points[2 * (row * (NotePage.COLUMNS + 1) + column)]
    private fun y(row: Int, column: Int) = mesh.points[2 * (row * (NotePage.COLUMNS + 1) + column) + 1]

    @Test fun flatAtStartAndFullyAboveSpineAtEnd() {
        mesh.project(0f)
        for (row in 0..NotePage.ROWS) for (column in 0..NotePage.COLUMNS) {
            assertEquals(480f * column / NotePage.COLUMNS, x(row, column), .001f)
            assertEquals(640f * row / NotePage.ROWS, y(row, column), .001f)
        }
        mesh.project(1f)
        for (row in 0..NotePage.ROWS) for (column in 0..NotePage.COLUMNS) {
            assertTrue(y(row, column) < 0f)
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
        for (step in 1..1000) {
            mesh.project(step / 1000f)
            for (col in 0..NotePage.COLUMNS) {
                val x = col * 480f / NotePage.COLUMNS
                val attached = x <= mesh.tear && mesh.flight == 0f
                assertTrue(y(0, col) <= 0f)
                if (attached) {
                    assertEquals(x, x(0, col), 0f)
                    assertEquals(0f, y(0, col), 0f)
                } else {
                    assertTrue(x(0, col) <= x)
                    if (x - mesh.tear > .001f) assertTrue(x(0, col) < x)
                    assertTrue(y(0, col) < 0f)
                }
            }
            // Whichever face is visible, its material point is the one
            // farther along the pull. The hidden mesh collapses to the rim.
            for (i in previous.indices) {
                val coordinate = minOf(mesh.points[i], mesh.underside[i])
                assertTrue(coordinate <= previous[i] + .001f)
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
