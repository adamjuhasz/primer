package org.primer.illustrations

import java.util.concurrent.CompletableFuture

/**
 * A cancelled turn can still be settling a paid response. Allow the next visit
 * to take over the UI immediately. Archive changes stay on the serial worker.
 */
class TurnRequests {
    class Ticket internal constructor(internal val from: Int, internal val cancelled: CompletableFuture<Unit>) {
        internal val calls = RefillCalls()
        fun <T> fetch(block: () -> T): T = calls.scope(block)
    }

    private var current: Ticket? = null
    @Synchronized fun busy() = current?.cancelled?.isDone == false

    @Synchronized fun claim(from: Int, directed: Boolean, cancelled: CompletableFuture<Unit>): Ticket? {
        if (busy() || cancelled.isDone) return null
        current?.let {
            // On a return to the same page, let an ordinary paid turn finish so
            // the new reader can reuse it. A different branch has no use for it.
            if (directed || it.from != from) it.calls.cancel()
        }
        return Ticket(from, cancelled).also { current = it }
    }

    @Synchronized fun finish(ticket: Ticket): Boolean {
        if (current !== ticket) return false
        current = null
        return !ticket.cancelled.isDone
    }

    @Synchronized fun reset() {
        current?.calls?.cancel()
        current = null
    }
}
