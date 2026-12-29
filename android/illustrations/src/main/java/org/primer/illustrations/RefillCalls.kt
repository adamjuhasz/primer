package org.primer.illustrations

import java.util.concurrent.CancellationException
import java.util.concurrent.Executors

/**
 * Background writer, speech and image requests enter a scope.
 * A directed turn can disconnect them without blocking the main thread or
 * interrupting archive writes. Never carry a scope forward on a pooled thread.
 */
internal class RefillCalls {
    companion object {
        private val local = ThreadLocal<RefillCalls>()
        private val closer = Executors.newFixedThreadPool(3)
        fun register(close: () -> Unit): () -> Unit = local.get()?.attach(close) ?: {}
    }

    private val pending = mutableSetOf<() -> Unit>()
    @Volatile var cancelled = false
        private set

    fun <T> scope(block: () -> T): T {
        check(local.get() == null)
        if (cancelled) throw CancellationException()
        local.set(this)
        return try { block() } finally { local.remove() }
    }

    private fun attach(close: () -> Unit): () -> Unit {
        synchronized(pending) {
            if (cancelled) throw CancellationException()
            pending.add(close)
        }
        return { synchronized(pending) { pending.remove(close) } }
    }

    fun cancel() {
        val requests = synchronized(pending) {
            if (cancelled) return
            cancelled = true
            pending.toList().also { pending.clear() }
        }
        requests.forEach { close -> closer.execute { runCatching { close() } } }
    }
}
