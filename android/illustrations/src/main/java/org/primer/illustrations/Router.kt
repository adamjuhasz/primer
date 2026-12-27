package org.primer.illustrations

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

private const val MODEL = "meta/muse-image-2"
private const val ROUTE = "meta"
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

private fun request(path: String, body: ByteArray?, key: String?): ByteArray {
    val conn = URL("https://openrouter.ai/api/v1/images$path").openConnection() as HttpsURLConnection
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
        }
        val limit = if (body == null) 1024 * 1024 else MAX_BODY
        val status = conn.responseCode
        if (status != 200) throw CatalogUnavailable(status)
        require(conn.contentLengthLong <= limit)
        return conn.inputStream.use { bounded(it, limit) }
    } finally {
        timer.cancel(false)
        conn.disconnect()
    }
}

private fun ByteArray.json(): JsonObject {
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
        val models = transport("/models", null, null).json().getAsJsonArray("data")
        require(models.count { it.asJsonObject["id"].asString == MODEL } == 1)
        val catalog = transport("/models/$MODEL/endpoints", null, null).json()
        require(catalog["id"].asString == MODEL)
        val endpoint = catalog.getAsJsonArray("endpoints").single {
            it.asJsonObject["provider_tag"].asString == ROUTE
        }.asJsonObject
        val price = endpoint.getAsJsonArray("pricing").single().asJsonObject
        require(price["billable"].asString == "output_image" && price["unit"].asString == "image")
        require(!price.has("variant") && price["cost_usd"].asJsonPrimitive.isNumber)
        val usd = price["cost_usd"].asString
        require(usd.matches(Regex("""0\.[0-9]{1,12}""")))
        return usd.toBigDecimal().movePointRight(6).setScale(0, RoundingMode.CEILING)
            .intValueExact().also { require(it in 1..10_000) }
    }

    fun generate(key: String, prompt: String, normalize: (ByteArray) -> ByteArray): Receipt {
        require(story.any { it.prompt == prompt })
        val body = JsonObject().apply {
            addProperty("model", MODEL)
            addProperty("prompt", prompt)
            addProperty("n", 1)
            addProperty("aspect_ratio", "3:4")
            addProperty("resolution", "768")
            addProperty("output_format", "jpeg")
            addProperty("response_format", "b64_json")
            add("provider", JsonObject().apply {
                add("only", com.google.gson.JsonArray().apply { add(ROUTE) })
                addProperty("allow_fallbacks", false)
                addProperty("data_collection", "deny")
            })
        }
        val result = transport("", body.toString().toByteArray(), key).json()
        val item = result.getAsJsonArray("data").single().asJsonObject
        require(!item.has("url") && item["b64_json"].asJsonPrimitive.isString)
        val encoded = item["b64_json"].asString
        require(encoded.length in 4..((MAX_IMAGE + 2) / 3 * 4))
        val raw = Base64.getDecoder().decode(encoded)
        require(raw.size <= MAX_IMAGE && Base64.getEncoder().encodeToString(raw) == encoded)
        val cost = result["usage"]?.asJsonObject?.get("cost")?.let {
            require(it.isJsonPrimitive && it.asJsonPrimitive.isNumber)
            it.asString
        }?.also { require(it.matches(Regex("""[0-9]{1,4}(\.[0-9]{1,12})?"""))) }
        return Receipt(normalize(raw), cost)
    }
}
