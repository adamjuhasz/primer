package org.primer.illustrations

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import com.google.gson.Strictness
import com.google.gson.stream.JsonReader
import com.google.gson.stream.JsonToken
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.math.RoundingMode
import java.net.URL
import java.util.Base64
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.net.ssl.HttpsURLConnection

private const val MODEL = "black-forest-labs/flux-3-image-klein"
private const val ROUTE = "black-forest-labs"
private const val RESOLUTION = "768"
private const val MAX_IMAGE = 8 * 1024 * 1024
private const val MAX_BODY = 12 * 1024 * 1024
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
    val timer = deadlines.schedule({ conn.disconnect() }, if (body == null) 35 else 165, TimeUnit.SECONDS)
    try {
        conn.connectTimeout = 10000
        conn.readTimeout = if (body == null) 20_000 else 150_000
        conn.useCaches = false
        conn.instanceFollowRedirects = false
        if (body != null) {
            conn.requestMethod = "POST"
            conn.doOutput = true
            conn.setFixedLengthStreamingMode(body.size)
            conn.setRequestProperty("Authorization", "Bearer ${requireNotNull(key)}")
            conn.setRequestProperty("Content-Type", "application/json")
            conn.outputStream.use { it.write(body) }
            mark("sent")
        }
        val limit = when {
            path == "/chat/completions" -> 64 * 1024
            body == null -> 1024 * 1024
            else -> MAX_BODY
        }
        val status = conn.responseCode
        mark("headers")
        if (status != 200) throw CatalogUnavailable(status)
        require(conn.contentLengthLong <= limit)
        return conn.inputStream.use { bounded(it, limit) }.also { mark("body") }
    } finally {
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
    fun quote(): Int {
        val catalog = transport("/images/models/$MODEL/endpoints", null, null).json()
        require(catalog["id"].asString == MODEL)
        val endpoint = catalog.getAsJsonArray("endpoints").single {
            it.asJsonObject["provider_tag"].asString == ROUTE
        }.asJsonObject
        // Multiple resolution tiers are normal. An unscoped fee or duplicate tier is not.
        val price = endpoint.getAsJsonArray("pricing").single {
            val row = it.asJsonObject
            require(row["billable"].asString == "output_image" && row["unit"].asString == "image")
            require(row["variant"].asJsonPrimitive.isString && row["variant"].asString.isNotBlank())
            row["variant"].asString == RESOLUTION
        }.asJsonObject
        require(price["cost_usd"].asJsonPrimitive.isNumber)
        val usd = price["cost_usd"].asString
        require(usd.matches(Regex("""0\.[0-9]{1,12}""")))
        return usd.toBigDecimal().movePointRight(6).setScale(0, RoundingMode.CEILING)
            .intValueExact().also { require(it in 1..8_000) }
    }

    internal fun draw(key: String, scene: String, hint: Refinement?, reference: ByteArray?, log: InferenceLog? = null): Receipt {
        val prompt = maplePrompt(scene) + hint?.suffix.orEmpty()
        return submit(key, prompt, reference, { it }, log)
    }

    fun generate(key: String, prompt: String, normalize: (ByteArray) -> ByteArray): Receipt {
        require(story.any { it.prompt == prompt } ||
            Refinement.entries.any { hint -> story.any { it.prompt + hint.suffix == prompt } })
        return submit(key, prompt, null, normalize)
    }

    private fun submit(key: String, prompt: String, reference: ByteArray?, normalize: (ByteArray) -> ByteArray, log: InferenceLog? = null): Receipt {
        val body = JsonObject().apply {
            addProperty("model", MODEL)
            if (reference == null) {
                addProperty("prompt", prompt)
            } else {
                validate(reference)
                addProperty("prompt", "Use the provided image as the base. Illustrate the next story beat, one moment later. " +
                    "Keep Maple, the setting and paper textures consistent. Change the action as described. $prompt")
                val url = "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(reference)
                val part = JsonObject().apply {
                    addProperty("type", "image_url")
                    add("image_url", JsonObject().apply { addProperty("url", url) })
                }
                add("input_references", JsonArray().apply { add(part) })
            }
            addProperty("n", 1)
            addProperty("aspect_ratio", "3:4")
            addProperty("resolution", RESOLUTION)
            addProperty("output_format", "jpeg")
            addProperty("response_format", "b64_json")
            add("provider", JsonObject().apply {
                add("only", JsonArray().apply { add(ROUTE) })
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
        val cost = result["usage"]?.asJsonObject?.get("cost")?.let {
            require(it.isJsonPrimitive && it.asJsonPrimitive.isNumber)
            it.asString
        }?.also { require(it.matches(Regex("""[0-9]{1,4}(\.[0-9]{1,12})?"""))) }
        return Receipt(normalize(raw), cost)
    }
}
