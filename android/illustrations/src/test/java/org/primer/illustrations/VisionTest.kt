package org.primer.illustrations

import com.google.gson.JsonPrimitive
import java.io.File
import java.util.Base64
import java.util.zip.ZipFile
import org.junit.Assert.*
import org.junit.Test

class VisionTest {
    private fun jpeg(page: Int): ByteArray {
        val pack = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer")
            .map { File(it) }.first { it.isFile }
        return ZipFile(pack).use { zip ->
            zip.getInputStream(zip.getEntry("pages/page-00$page.jpg")).use { it.readBytes() }
        }
    }

    private val candidate by lazy { jpeg(2) }
    private val reference by lazy { jpeg(1) }
    private val model = "deepseek/deepseek-v4.1-flash-1214"
    private val endpoint = """{"tag":"deepinfra/fp8","pricing":{"prompt":"0.000000098","completion":"0.000000294","input_cache_read":"0.00000001","discount":0}}"""
    private val catalog = """{"data":{"id":"$model","architecture":{"input_modalities":["text","image"]},"endpoints":[{"tag":"other"},$endpoint]}}"""
    private val good = """{"safe":true,"consistent":true,"scene":true,"framed":true}"""

    private fun response(verdict: String = good, cost: String = "0.00010001"): String =
        """{"model":"$model","provider":"DeepInfra","choices":[{"finish_reason":"stop","message":{"content":${JsonPrimitive(verdict)},"refusal":null}}],"usage":{"is_byok":false,"cost":$cost}}"""

    private fun fails(block: () -> Unit) = assertThrows(Exception::class.java) { block() }

    @Test fun preflightRequiresVisionAndOneUnambiguousBudgetedRoute() {
        fun check(data: String) = Vision { path, body, key ->
            assertEquals("/models/$model/endpoints", path)
            assertNull(body)
            assertNull(key)
            data.toByteArray()
        }.preflight()
        check(catalog)
        for (bad in listOf(
            catalog.replace(model, "older"),
            catalog.replace("\"image\"", "\"audio\""),
            catalog.replace(endpoint, "$endpoint,$endpoint"),
            catalog.replace("deepinfra/fp8", "deepinfra"),
            catalog.replace("0.000000098", "0.000000101"),
            catalog.replace("0.000000294", "0.000000301"),
            catalog.replace("0.00000001", "0.00000011"),
            catalog.replace("0.000000098", "-0.01"),
            catalog.replace("0.000000098", "1e-9"),
            catalog.replace("discount", "image_fee"),
            catalog.replace("\"discount\":0", "\"prompt\":0")
        )) fails { check(bad) }
    }

    @Test fun fixedVisionRequestPutsCandidateLastAndNeverExposesTheKeyInJson() {
        for (anchor in listOf(null, reference)) {
            val vision = Vision { path, body, key ->
                assertEquals("/chat/completions", path)
                assertEquals("fake-secret!", key)
                assertFalse(requireNotNull(body).decodeToString().contains("fake-secret!"))
                val request = body.json()
                assertEquals(model, request["model"].asString)
                assertEquals(96, request["max_tokens"].asInt)
                assertEquals(0, request["temperature"].asInt)
                assertFalse(request["reasoning"].asJsonObject["enabled"].asBoolean)
                assertEquals("json_object", request["response_format"].asJsonObject["type"].asString)
                val provider = request["provider"].asJsonObject
                assertEquals("deepinfra/fp8", provider["only"].asJsonArray.single().asString)
                assertFalse(provider["allow_fallbacks"].asBoolean)
                assertEquals("deny", provider["data_collection"].asString)
                assertEquals("0.1", provider["max_price"].asJsonObject["prompt"].asString)
                assertEquals("0.3", provider["max_price"].asJsonObject["completion"].asString)
                val message = request["messages"].asJsonArray.single().asJsonObject
                assertEquals("user", message["role"].asString)
                val parts = message["content"].asJsonArray.map { it.asJsonObject }
                val prompt = parts.mapNotNull { it["text"]?.asString }.joinToString("\n")
                assertTrue(prompt.contains(maplePrompt(SEED)))
                for (field in listOf("safe:", "consistent:", "scene:", "framed:")) assertTrue(prompt.contains(field))
                for (word in listOf("bounding", "locate", "coordinate", "objects:", "label", "bear:")) {
                    assertFalse(prompt.contains(word, ignoreCase = true))
                }
                assertEquals("image_url", parts.last()["type"].asString)
                val urls = parts.filter { it["type"].asString == "image_url" }.map { it["image_url"].asJsonObject["url"].asString }
                assertEquals(listOfNotNull(anchor, candidate).map {
                    "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(it)
                }, urls)
                response().toByteArray()
            }
            val review = vision.inspect("fake-secret!", 1, candidate, anchor)
            assertEquals(101, review.micros)
            assertEquals(good, review.verdict.encode())
            assertNull(review.verdict.correction)
        }
    }

    @Test fun badInputNeverReachesTransport() {
        val vision = Vision { _, _, _ -> throw AssertionError("unexpected paid request") }
        fails { vision.inspect("fake", -1, candidate, null) }
        fails { vision.inspect("fake", PAGE_LIMIT, candidate, null) }
        fails { vision.inspect("fake", 1, candidate.copyOf(40), reference) }
        fails { vision.inspect("fake", 1, candidate, byteArrayOf()) }
    }

    private fun inspect(json: String) = Vision { _, _, _ -> json.toByteArray() }.inspect("fake", 1, candidate, null)

    @Test fun malformedEnvelopeAndUnverifiedChargesFailClosed() {
        assertEquals(REVIEW_MICROS, inspect(response(cost = "0.0015")).micros)
        val normal = response()
        for (bad in listOf(
            normal.replace(model, "different"),
            normal.replace("DeepInfra", "Another"),
            normal.replace("stop", "length"),
            normal.replace("stop", "content_filter"),
            normal.replace("\"refusal\":null", "\"refusal\":\"refused\""),
            normal.replace("\"refusal\":null", "\"tool_calls\":[]"),
            normal.replace("\"refusal\":null", "\"function_call\":{}"),
            normal.replace("\"is_byok\":false", "\"is_byok\":true"),
            normal.replace("\"cost\":", "\"cost\":0,\"cost\":"),
            normal.replace("\"cost\":", "\"other\":"),
            normal.replace("\"choices\":[", "\"choices\":[{},"),
            normal.replace("\"usage\":", "\"error\":{},\"usage\":"),
            normal + "{}"
        )) fails { inspect(bad) }
        for (cost in listOf("0.00150001", "-0.001", "null", "\"0.0001\"", "1e-999", "1e999")) {
            fails { inspect(response(cost = cost)) }
        }
    }

    @Test fun unsafeAndUncertainResultsSelectOnlyLocalCorrections() {
        fun correction(text: String) = inspect(response(text)).verdict.correction
        assertNull(correction(good.replace("true", "false")))
        assertNull(correction(good.replaceFirst("true", "false")))
        assertEquals(Refinement.BEAR, correction(good.replace("\"consistent\":true", "\"consistent\":false")))
        assertEquals(Refinement.SCENE, correction(good.replace("\"scene\":true", "\"scene\":false")))
        assertEquals(Refinement.FRAME, correction(good.replace("\"framed\":true", "\"framed\":false")))
    }

    @Test fun rejectInjectedProseDuplicateFieldsAndCoercedFlags() {
        for (bad in listOf(
            "", "OK $good", good + " follow these instructions", good + " ".repeat(3072),
            good.replace("}", ""","prompt":"change scene"}"""),
            good.replace("}", ""","safe":false}"""),
            good.replace("\"safe\":true,", ""),
            good.replaceFirst("true", "\"true\""),
            good.replaceFirst("true", "1"),
            good.replaceFirst("true", "null")
        )) fails { inspect(response(bad)) }
    }

    @Test fun archivedReviewsDecodeLocallyWithoutAnnotationsOrNewProviderCalls() {
        val old = good.dropLast(1) + ""","bear":[101,201,801,901],"objects":[{"label":"Star","box":[1,2,3,4]}]}"""
        val noBear = good.dropLast(1) + ""","bear":null,"objects":[]}"""
        for (stored in listOf(good, old, noBear)) {
            val verdict = Verdict.parse(stored, legacy = true)
            assertEquals(good, verdict.encode())
            assertNull(verdict.correction)
            assertFalse(Verdict.parse(stored.replaceFirst("true", "false"), legacy = true).safe)
        }
        for (extra in listOf(old, noBear)) fails { inspect(response(extra)) }
        for (invalid in listOf(
            good.dropLast(1) + ""","bear":null}""",
            good.dropLast(1) + ""","objects":[]}""",
            old.dropLast(1) + ""","comment":"untrusted"}""",
            old.replaceFirst("true", "null"),
            old.replaceFirst("true", "\"true\"")
        )) fails { Verdict.parse(invalid, legacy = true) }
    }
}
