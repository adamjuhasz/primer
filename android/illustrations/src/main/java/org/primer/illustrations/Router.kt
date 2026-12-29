package org.primer.illustrations

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import com.google.gson.Strictness
import com.google.gson.stream.JsonReader
import com.google.gson.stream.JsonToken
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.math.BigDecimal
import java.math.RoundingMode
import java.net.URL
import java.util.Base64
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.net.ssl.HttpsURLConnection

private const val MODEL = "black-forest-labs/flux-3-image-klein"
private const val ROUTE = "black-forest-labs"
private const val RESOLUTION = "768"
internal const val SHEET_MODEL = "meta/muse-image-2"
// Three simultaneous downloads share the old single-response allowance.
// Leave room in each JSON envelope for Base64 padding and provider metadata.
private const val MAX_BODY = 4 * 1024 * 1024
internal const val MAX_IMAGE = (MAX_BODY - 16 * 1024) / 4 * 3
private val deadlines = Executors.newSingleThreadScheduledExecutor()

internal fun bounded(input: InputStream, limit: Int): ByteArray {
    val out = ByteArrayOutputStream()
    val buf = ByteArray(16384)
    while (true) {
        val count = input.read(buf)
        if (count == -1) return out.toByteArray()
        require(count > 0 && out.size() + count <= limit)
        out.write(buf, 0, count)
    }
}

class CatalogUnavailable(val status: Int) : java.io.IOException()

internal fun request(path: String, body: ByteArray?, key: String?) =
    timedRequest(path, body, key) {}

/** Marker names only. Never forward URLs, headers, keys, prompts, images or response content. */
internal fun timedRequest(path: String, body: ByteArray?, key: String?, mark: (String) -> Unit): ByteArray {
    mark("start")
    require(path.startsWith('/'))
    val conn = URL("https://openrouter.ai/api/v1$path").openConnection() as HttpsURLConnection
    val speech = path == "/audio/speech"
    val seconds = when {
        speech -> 25L
        body == null -> 35L
        else -> 165L
    }
    val started = System.nanoTime()
    val detach = RefillCalls.register { conn.disconnect() }
    val timer = deadlines.schedule({ conn.disconnect() }, seconds, TimeUnit.SECONDS)
    try {
        conn.connectTimeout = 10000
        conn.readTimeout = if (body == null || speech) 20_000 else 150_000
        conn.useCaches = false
        conn.instanceFollowRedirects = false
        if (body != null) {
            conn.requestMethod = "POST"
            conn.doOutput = true
            conn.setFixedLengthStreamingMode(body.size)
            conn.setRequestProperty("Authorization", "Bearer ${requireNotNull(key)}")
            conn.setRequestProperty("Content-Type", "application/json")
            if (speech) conn.setRequestProperty("Accept", "audio/mpeg")
            conn.outputStream.use { it.write(body) }
            mark("sent")
        }
        val limit = when {
            speech -> MAX_SPEECH
            path == "/chat/completions" -> 64 * 1024
            body == null -> 1024 * 1024
            else -> MAX_BODY
        }
        val status = conn.responseCode
        mark("headers")
        if (status != 200) throw CatalogUnavailable(status)
        require(conn.contentLengthLong <= limit)
        if (speech) {
            val mime = conn.contentType?.substringBefore(';')?.trim()?.lowercase()
            require(mime in setOf("audio/mpeg", "audio/mp3", "application/octet-stream"))
        }
        return conn.inputStream.use { bounded(it, limit) }.also {
            if (speech) {
                require(conn.contentLengthLong < 0 || conn.contentLengthLong == it.size.toLong())
                require(System.nanoTime() - started < TimeUnit.SECONDS.toNanos(seconds))
            }
            mark("body")
        }
    } finally {
        detach()
        timer.cancel(false)
        conn.disconnect()
    }
}

internal fun ByteArray.json(): JsonObject {
    fun open() = JsonReader(inputStream().reader(Charsets.UTF_8)).apply { strictness = Strictness.STRICT }
    // Bound the tree before Gson allocates it and reject duplicate prices or media fields.
    val scan = open()
    var nodes = 0
    fun inspect(depth: Int) {
        require(depth <= 32 && ++nodes <= 50000)
        when (scan.peek()) {
            JsonToken.BEGIN_OBJECT -> {
                scan.beginObject()
                val names = hashSetOf<String>()
                while (scan.hasNext()) {
                    val name = scan.nextName()
                    require(name.length <= 256 && names.add(name))
                    inspect(depth + 1)
                }
                scan.endObject()
            }
            JsonToken.BEGIN_ARRAY -> {
                scan.beginArray()
                while (scan.hasNext()) inspect(depth + 1)
                scan.endArray()
            }
            else -> scan.skipValue()
        }
    }
    inspect(0)
    val reader = open()
    return JsonParser.parseReader(reader).asJsonObject.also {
        require(reader.peek() == JsonToken.END_DOCUMENT && !it.has("error"))
    }
}

class Router(private val transport: (String, ByteArray?, String?) -> ByteArray = ::request) {
    internal fun draw(key: String, scene: String, hint: Refinement?, reference: ByteArray?, log: InferenceLog? = null): Receipt {
        val prompt = if (reference == null) maplePrompt(scene) else continuationPrompt(scene)
        return submit(key, prompt + hint?.suffix.orEmpty(), reference, { it }, log)
    }

    fun generate(key: String, prompt: String, normalize: (ByteArray) -> ByteArray): Receipt {
        require(story.any { it.prompt == prompt } ||
            Refinement.entries.any { hint -> story.any { it.prompt + hint.suffix == prompt } })
        return submit(key, prompt, null, normalize)
    }

    internal fun drawSheet(
        key: String, scenes: List<String>, layout: SheetLayout, reference: ByteArray?, log: InferenceLog? = null
    ): Receipt {
        require(scenes.size == layout.cells && scenes.all(NextScene::isGenerated))
        val hero = character(scenes.first())
        require(scenes.all { character(it) == hero })
        val prompt = buildString {
            if (layout.cells == 4) {
                append("Four separate full-bleed picture book pages in one precise two by two grid. ")
                append("Four equal portrait panels, straight cuts exactly halfway across and halfway down. ")
            } else {
                append("Create ${layout.cells} separate full-bleed picture book pages in one precise grid. ")
                append("Use ${layout.columns} columns and ${layout.rows} rows of equal portrait panels. ")
            }
            append("No gutters, borders, lettering or labels. Keep all objects inside their own panel. ")
            if (reference == null) {
                append("Original tactile cut-paper picture book. $hero is ${heroes.getValue(hero)}. ")
                append("Use soft luminous colors and delicate paper texture throughout. ")
            } else {
                append("Use the reference for $hero's character design and cut-paper texture only. ")
            }
            append("Rebuild the entire background, pose and camera angle for each event. ")
            append("Show one large readable action, a clear silhouette and a simple setting in each panel.")
            val positions = listOf("Top left", "Top right", "Bottom left", "Bottom right")
            for ((index, scene) in scenes.withIndex()) {
                val position = if (layout.cells == 4) positions[index]
                    else "Row ${index / layout.columns + 1}, column ${index % layout.columns + 1}"
                append(" $position: ${scene.trimEnd('.')}.")
            }
        }
        return submit(key, prompt, reference, { it }, log, layout)
    }

    private fun submit(
        key: String, prompt: String, reference: ByteArray?, normalize: (ByteArray) -> ByteArray,
        log: InferenceLog? = null, layout: SheetLayout? = null
    ): Receipt {
        val body = JsonObject().apply {
            addProperty("model", if (layout == null) MODEL else SHEET_MODEL)
            addProperty("prompt", prompt)
            if (reference != null) {
                validate(reference)
                val url = "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(reference)
                val part = JsonObject().apply {
                    addProperty("type", "image_url")
                    add("image_url", JsonObject().apply { addProperty("url", url) })
                }
                add("input_references", JsonArray().apply { add(part) })
            }
            addProperty("n", 1)
            addProperty("aspect_ratio", layout?.aspectRatio ?: "3:4")
            addProperty("resolution", if (layout == null) RESOLUTION else "2K")
            addProperty("output_format", "jpeg")
            addProperty("response_format", "b64_json")
            add("provider", JsonObject().apply {
                add("only", JsonArray().apply { add(if (layout == null) ROUTE else "meta") })
                addProperty("allow_fallbacks", false)
                addProperty("data_collection", "deny")
            })
        }
        val result = infer(transport, "/images", body, key, log)
        log?.checking("image")
        val item = result.getAsJsonArray("data").single().asJsonObject
        require(!item.has("url") && item["b64_json"].asJsonPrimitive.isString)
        val encoded = item["b64_json"].asString
        require(encoded.length in 4..((MAX_IMAGE + 2) / 3 * 4))
        val raw = Base64.getDecoder().decode(encoded)
        require(raw.size <= MAX_IMAGE && Base64.getEncoder().encodeToString(raw) == encoded)
        log?.checking("usage")
        return Receipt(normalize(raw), result.reportedPrice()?.toPlainString())
    }
}

// Bound untrusted numeric syntax and exponent expansion. Prices never gate a subsequent call.
internal fun JsonObject.reportedPrice(includeLinked: Boolean = false): BigDecimal? {
    val usage = get("usage")?.takeUnless { it.isJsonNull }?.asJsonObject ?: return null
    fun JsonObject.amount(field: String): BigDecimal? {
        val price = get(field)?.takeUnless { it.isJsonNull }?.asJsonPrimitive ?: return null
        require(price.isNumber && price.asString.length <= 32)
        return price.asBigDecimal.also { require(it.signum() >= 0 && it.scale() in -16..24) }
    }
    val router = usage.amount("cost")
    // Linked accounts pay the upstream bill separately. Ordinary receipts already include it.
    if (!includeLinked || usage["is_byok"]?.takeUnless { it.isJsonNull }?.asBoolean != true) return router
    val upstream = usage["cost_details"]?.takeUnless { it.isJsonNull }?.asJsonObject
        ?.amount("upstream_inference_cost")
    return requireNotNull(router).add(requireNotNull(upstream))
}

internal fun BigDecimal.toMicros() = movePointRight(6).setScale(0, RoundingMode.CEILING).toBigIntegerExact()
