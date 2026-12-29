package org.primer.illustrations

import com.google.gson.JsonArray
import com.google.gson.JsonNull
import com.google.gson.JsonObject
import java.io.File
import java.math.BigInteger
import java.security.MessageDigest
import java.util.Base64

/** Raised only after journaling and before the transport has been invoked. */
internal class VoiceCanceledBeforeSend : IllegalStateException()

/** One record per exclusive billing slot. No HTTP headers, exception messages or raw envelopes. */
internal class InferenceLog(
    private val dir: File, private val index: Int, private val part: String,
    private val parent: Int = index - 1,
    private val voiceActive: (() -> Boolean)? = null
) {
    companion object {
        private const val LIMIT = 96 * 1024
        private val stages = listOf("plan", "retry", "draw", "inspect", "speak")
        private fun slot(dir: File, index: Int, part: String) = File(dir, "$index-inference-$part.json")

        // Only a definitive, logged rejection can authorize recovery of an old unfinished plan.
        fun rejectedPlan(dir: File, index: Int): UnusableScene? = runCatching {
            val row = slot(dir, index, "plan").inputStream().use { bounded(it, LIMIT) }.json()
            require(row["page"].asInt == index + 1 && row["stage"].asString == "plan")
            require(row["outcome"].asString == "failed-finish" && row["finishReason"].asString == "length")
            val cost = row["priceUsd"]?.takeUnless { it.isJsonNull }?.asBigDecimal
            require(cost == null || (cost.signum() >= 0 && cost.scale() in -16..24 && cost.precision() <= 32))
            UnusableScene(cost?.toMicros())
        }.getOrNull()

        fun pricedRejection(dir: File, index: Int, receipt: String): Boolean = runCatching {
            require(receipt.matches(Regex("done [0-9]{1,54}")))
            val row = slot(dir, index, "plan").inputStream().use { bounded(it, LIMIT) }.json()
            require(row["page"].asInt == index + 1 && row["stage"].asString == "plan")
            require(receipt == "done ${row["accountedMicrosUsd"].asString}")
            val outcome = row["outcome"].asString
            when (row["finishReason"].asString) {
                "stop" -> outcome in setOf("failed-page", "failed-repeat", "failed-message")
                "length" -> outcome == "failed-finish"
                else -> false
            }
        }.getOrDefault(false)

        fun rows(dir: File, indices: IntRange) = buildList {
            for (index in indices) for (part in stages) {
                val file = slot(dir, index, part)
                if (file.isFile) {
                    val record = try {
                        file.inputStream().use { bounded(it, LIMIT) }.json()
                    } catch (_: Exception) {
                        JsonObject().apply {
                            addProperty("page", index + 1)
                            addProperty("stage", part)
                            addProperty("outcome", "unreadable")
                        }
                    }
                    add(record.toString())
                }
            }
        }
    }

    private val row = JsonObject().apply {
        addProperty("page", index + 1)
        addProperty("stage", part)
        add("priceUsd", JsonNull.INSTANCE)
        add("latencyUs", JsonNull.INSTANCE)
        add("result", JsonNull.INSTANCE)
    }
    private var phase = "request"
    private var started = false

    // A voice request and even a rejected reply may contain the same private note.
    private var omitText = voiceActive != null
    fun omitText() {
        check(!started)
        omitText = true
    }

    private fun save(outcome: String) {
        row.addProperty("outcome", outcome)
        val bytes = row.toString().toByteArray()
        require(bytes.size <= LIMIT)
        slot(dir, index, part).writeSafely(bytes)
    }

    // Copy text in order, replacing each inline JPEG with its immutable private archive name.
    fun start(body: JsonObject) {
        check(!started && index >= 0 && part in stages)
        val model = body["model"].asString
        row.addProperty("model", model)
        if (model == BATCH_WRITER_MODEL) {
            val schema = body["response_format"].asJsonObject["json_schema"].asJsonObject["schema"].asJsonObject
            val count = schema["properties"].asJsonObject["pages"].asJsonObject["minItems"].asInt
            require(StoryPage.supportedBatchSize(count))
            row.addProperty("plannedPages", count)
        }
        val only = body["provider"]?.asJsonObject?.get("only")
        row.addProperty("route", only?.asJsonArray?.single()?.asString ?: model.substringAfter(':', "auto"))
        if (part == "speak") {
            val input = body["input"].asString
            if (!omitText) row.addProperty("prompt", input)
            row.addProperty("voice", body["voice"].asString)
            row.addProperty("estimatedMicrosUsd", speechMicros(input))
        } else if (part == "draw") {
            if (!omitText) row.addProperty("prompt", body["prompt"].asString)
            if (body.has("input_references")) row.addProperty("reference", "$parent-page")
        } else if (!omitText) {
            val messages = JsonArray()
            for (item in body["messages"].asJsonArray) {
                val message = item.asJsonObject
                val content = message["content"]
                messages.add(JsonObject().apply {
                    addProperty("role", message["role"].asString)
                    if (content.isJsonPrimitive) addProperty("content", content.asString)
                    else add("content", JsonArray().apply {
                        val parts = content.asJsonArray
                        for ((i, entry) in parts.withIndex()) {
                            val chunk = entry.asJsonObject
                            if (chunk.has("text")) add(chunk["text"].asString)
                            else add(JsonObject().apply {
                                addProperty("image", if (i == parts.size() - 1) "$index-page" else "0-page")
                            })
                        }
                    })
                })
            }
            row.add("prompt", messages)
        }
        row.addProperty("startedAtEpochMs", System.currentTimeMillis())
        save("started")
        started = true
        // Serialization, key lookup and journal I/O can outlive a foreground visit.
        val active = try { voiceActive?.invoke() ?: true } catch (_: Exception) { false }
        if (!active) {
            phase = "inactive"
            throw VoiceCanceledBeforeSend()
        }
        phase = "transport"
    }

    fun elapsed(ns: Long) {
        row.addProperty("latencyUs", ns / 1000)
    }

    fun checking(name: String) { phase = name }

    private fun redacted(text: String, key: String) =
        if (text.contains(key) || text.contains("sk-or-", true) || text.contains("Bearer ", true))
            "[redacted]" else text

    // Capture visible model output before validation, including an unusable caption.
    fun received(response: JsonObject, key: String) {
        phase = "response"
        runCatching { response.reportedPrice(includeLinked = row.has("plannedPages")) }.getOrNull()?.let { row.addProperty("priceUsd", it) }
        if (part == "draw") return
        if (!omitText) response["provider"]?.takeIf { it.isJsonPrimitive && it.asJsonPrimitive.isString }
            ?.asString?.takeIf { it.isNotBlank() && it.length <= 128 }
            ?.let { row.addProperty("provider", redacted(it, key)) }
        val choice = response["choices"]?.takeIf { it.isJsonArray }?.asJsonArray
            ?.firstOrNull()?.takeIf { it.isJsonObject }?.asJsonObject ?: return
        val finish = choice["finish_reason"]?.takeIf { it.isJsonPrimitive }?.asString
        if (finish in setOf("stop", "length", "content_filter", "tool_calls", "error"))
            row.addProperty("finishReason", finish)
        if (omitText) return
        val message = choice["message"]?.takeIf { it.isJsonObject }?.asJsonObject ?: return
        val text = message["content"]?.takeIf { it.isJsonPrimitive && it.asJsonPrimitive.isString }?.asString
        if (text != null) {
            val safe = redacted(text, key)
            val limit = if (row.has("plannedPages")) 64 * 1024 else 2048
            row.addProperty("result", safe.take(limit))
            // Keep rejection metadata durable even for a hostile escape-heavy response.
            if (row.toString().toByteArray().size > LIMIT - 512) {
                row.addProperty("result", safe.take(2048))
            }
            if (safe.length > row["result"].asString.length) row.addProperty("truncated", true)
        }
    }

    fun image(bytes: ByteArray) {
        media(bytes, "image", "$index-raw")
    }

    fun speech(bytes: ByteArray) {
        media(bytes, "audio", "mp3")
    }

    private fun media(bytes: ByteArray, kind: String, value: String) {
        row.add("result", JsonObject().apply {
            addProperty(kind, value)
            addProperty("bytes", bytes.size)
            addProperty("sha256Base64", Base64.getEncoder().encodeToString(
                MessageDigest.getInstance("SHA-256").digest(bytes)))
        })
    }

    fun finish(cost: BigInteger?, error: Exception?) {
        if (!started) return
        if (cost != null) row.addProperty("accountedMicrosUsd", cost)
        if (error is CatalogUnavailable) row.addProperty("httpStatus", error.status)
        // A diagnostic write failure can leave "started". Never change billing or retry the POST.
        try { save(if (error == null) "complete" else "failed-$phase") }
        catch (_: Exception) { /* the billing journal remains authoritative */ }
    }
}

/** Measure just the transport, leaving serialization, validation and journal I/O outside it. */
internal fun infer(
    transport: (String, ByteArray?, String?) -> ByteArray,
    path: String, payload: JsonObject, key: String, log: InferenceLog?
): JsonObject {
    val body = payload.toString().toByteArray()
    log?.start(payload)
    val start = System.nanoTime()
    val bytes = try { transport(path, body, key) }
        finally { log?.elapsed(System.nanoTime() - start) }
    log?.checking("json")
    return bytes.json().also { log?.received(it, key) }
}
