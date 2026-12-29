package org.primer.illustrations

import java.io.File
import java.security.MessageDigest
import java.util.Base64
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.Executor
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

/** A seed owns one durable voice, independent of the hero and of the active branch.
 * Speech has its own journal. A lost reply must neither stall pictures nor buy another clip. */
internal class StorySpeech(
    private val dir: File,
    private val id: Int,
    private val router: SpeechRouter = SpeechRouter(),
    private val requests: Executor = network,
    private val reads: Executor = disk,
    private val pick: (List<String>) -> String = { it.random() }
) {
    companion object {
        private val voices = listOf("sarah", "george", "lily")
        private val network = ThreadPoolExecutor(2, 2, 30, TimeUnit.SECONDS, ArrayBlockingQueue(MapleBook.MAX_WINDOW)).apply {
            allowCoreThreadTimeOut(true)
        }
        // While scrubbing, the last requested page is the only one still visible.
        private val disk = ThreadPoolExecutor(1, 1, 30, TimeUnit.SECONDS, ArrayBlockingQueue(1),
            ThreadPoolExecutor.DiscardOldestPolicy()).apply { allowCoreThreadTimeOut(true) }
        private class Flight(var listener: ((File?) -> Unit)? = null)
        private val active = mutableMapOf<File, Flight>()

        private fun savedVoice(folder: File): String? {
            val name = File(folder, "narrator")
            if (!name.exists()) return null
            return name.inputStream().use { bounded(it, 16) }.decodeToString().also { require(it in voices) }
        }
    }

    private fun audio(n: Int) = File(dir, "$n-voice.mp3")
    private fun journal(n: Int) = File(dir, "$n-bill-speak")
    private val storage = Book(dir)

    // Only the serial generation worker assigns a voice. Reopening, reading and
    // reusing a prepared reset never reroll or initiate speech.
    private fun assignVoice(): String {
        savedVoice(dir)?.let { return it }
        val previous = if (id > 0) {
            val root = requireNotNull(dir.parentFile)
            savedVoice(File(root, storyFolder(skippedAfter(root, id - 1) ?: (id - 1))))
        } else null
        val options = voices.filter { it != previous }
        val chosen = pick(options)
        require(chosen in options)
        File(dir, "narrator").writeSafely(chosen.toByteArray())
        storage.syncDirectory()
        return chosen
    }

    private fun proof(n: Int, voice: String, clip: ByteArray): String {
        val hash = MessageDigest.getInstance("SHA-256")
        hash.update("turbo|$id|$n|$voice|".toByteArray())
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hash.digest(clip))
    }

    /** Called only from a newly reserved drawing, never on playback or archive recovery. */
    fun start(n: Int, script: String, key: () -> String, ready: () -> Boolean,
              directed: Boolean = false, background: RefillCalls? = null) {
        if (script.isBlank()) return
        val voice = assignVoice()
        val path = audio(n)
        val slot = journal(n)
        if (slot.exists() || path.exists()) return
        synchronized(active) {
            if (active.containsKey(path)) return
            active[path] = Flight()
        }
        fun finish(file: File?) {
            val listener = synchronized(active) { active.remove(path)?.listener }
            listener?.invoke(file)
        }
        fun skip() {
            if (slot.createNewFile()) slot.writeSafely("skipped".toByteArray())
        }
        try {
            requests.execute {
                val result = runCatching {
                    if (!ready()) {
                        skip()
                        return@runCatching null
                    }
                    val token = key()
                    if (!slot.createNewFile()) return@runCatching null
                    slot.writeSafely("pending".toByteArray())
                    storage.syncDirectory()
                    val log = InferenceLog(dir, n, "speak", voiceActive = if (directed) ready else null)
                    try {
                        if (!ready()) throw VoiceCanceledBeforeSend()
                        val mp3 = if (background == null) router.speak(token, voice, script, log)
                            else background.scope { router.speak(token, voice, script, log) }
                        log.checking("archive")
                        val estimate = speechMicros(script)
                        path.writeSafely(mp3)
                        storage.syncDirectory()
                        slot.writeSafely("estimated $estimate ${proof(n, voice, mp3)}".toByteArray())
                        storage.syncDirectory()
                        log.finish(estimate, null)
                        path
                    } catch (error: VoiceCanceledBeforeSend) {
                        log.finish(java.math.BigInteger.ZERO, error)
                        slot.writeSafely("skipped".toByteArray())
                        storage.syncDirectory()
                        null
                    } catch (error: Exception) {
                        log.finish(null, error)
                        throw error
                    }
                }.getOrNull()
                finish(result)
            }
        } catch (_: java.util.concurrent.RejectedExecutionException) {
            try { skip() } finally { finish(null) }
        }
    }

    fun load(n: Int, done: (File?) -> Unit) {
        val path = audio(n)
        synchronized(active) {
            active[path]?.let { it.listener = done; return }
        }
        reads.execute {
            val result = runCatching {
                if (!path.isFile) return@runCatching null
                val voice = requireNotNull(savedVoice(dir))
                val clip = path.inputStream().use { bounded(it, MAX_SPEECH) }
                val billing = journal(n).inputStream().use { bounded(it, 128) }.decodeToString()
                require(billing.startsWith("estimated ") && billing.substringAfterLast(' ') == proof(n, voice, clip))
                path
            }.getOrNull()
            done(result)
        }
    }

    // Queried only through the privileged diagnostics provider. Speech prices
    // are estimates, separate from the text/image provider-reported spend.
    fun status(count: Int): String {
        val voice = savedVoice(dir) ?: return ""
        var estimated = 0L
        var unknown = 0
        var skipped = 0
        for (n in 0..count) {
            val slot = journal(n)
            if (!slot.isFile) continue
            val value = slot.inputStream().use { bounded(it, 128) }.decodeToString()
            when {
                value == "skipped" -> skipped++
                value.startsWith("estimated ") -> estimated += value.split(' ')[1].toLong()
                else -> unknown++
            }
        }
        return " narrator=$voice speechEstimateMicros=$estimated speechUnresolved=$unknown speechSkipped=$skipped"
    }
}
