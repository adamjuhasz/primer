package org.primer.illustrations

import com.google.gson.JsonPrimitive
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class BatchPlanTest {
    @get:Rule val temp = TemporaryFolder()

    private val objects = "kite bell pear boat cup hat nest spoon drum flower apple basket leaf shell star stone"
        .split(" ")

    private fun page(i: Int, hero: String = "Maple") = """{
        "illustration":"$hero carries a little ${objects[i]}",
        "lines":[{"cue":"natural","text":"A ${objects[i]}!"},{"cue":"excited","text":"Look!"}],
        "memory":{"story_so_far":"Found a ${objects[i]}.","remember":"","in_play":""}
    }""".toByteArray().json()

    private fun batch(size: Int = 10) =
        """{"pages":[${(0 until size).joinToString { page(it).toString() }}]}""".toByteArray().json()

    private fun response(content: String, finish: String = "stop", model: String = BATCH_WRITER_MODEL) =
        """{"model":"$model","choices":[{"finish_reason":"$finish","message":{"content":${JsonPrimitive(content)}}}],"usage":{"cost":0.0000401}}""".toByteArray()

    private fun plan(content: String, previous: List<StoryPage> = emptyList(),
                     openings: List<String> = emptyList()): BatchPlan =
        NextScene { _, _, _ -> response(content) }.planBatch("fake-secret", "Maple", previous,
            previous.size + 1, openings)

    @Test fun sheetSizesDrivePromptSchemaAndExactResponseCount() {
        for (size in listOf(8, 12, 16)) {
            val content = batch(size).toString()
            val writer = NextScene { _, body, _ ->
                val request = requireNotNull(body).json()
                val schema = request.getAsJsonObject("response_format").getAsJsonObject("json_schema")
                    .getAsJsonObject("schema")
                val pages = schema.getAsJsonObject("properties").getAsJsonObject("pages")
                assertEquals(size, pages["minItems"].asInt)
                assertEquals(size, pages["maxItems"].asInt)
                val system = request.getAsJsonArray("messages")[0].asJsonObject["content"].asString
                assertTrue(system.contains("Give us $size consecutive pages"))
                assertTrue(system.contains("Give $size fresh, complete pages"))
                assertEquals(schema.toString(), system.substringAfterLast('\n'))
                response(content)
            }
            val plan = writer.planBatch("fake-secret", "Maple", emptyList(), 1, retry = true, batchSize = size)
            assertEquals((0 until size).map { page(it) }, plan.pages.map { it.encode().json() })
            assertEquals(size, StoryPage.decodeBatch(content.toByteArray()).size)
            val mismatch = NextScene { _, _, _ -> response(batch().toString()) }
            assertEquals(41.toBigInteger(), assertThrows(UnusableScene::class.java) {
                mismatch.planBatch("fake-secret", "Maple", emptyList(), 1, batchSize = size)
            }.micros)
        }
        assertEquals(10, StoryPage.decodeBatch(batch().toString().toByteArray()).size)
    }

    @Test fun unsupportedSizesFailBeforeTransportAndOnDisk() {
        val writer = NextScene { _, _, _ -> throw AssertionError("Unexpected request") }
        for (size in listOf(0, 9, 11, 15)) {
            assertThrows(IllegalArgumentException::class.java) {
                writer.planBatch("fake-secret", "Maple", emptyList(), 1, batchSize = size)
            }
            assertThrows(IllegalArgumentException::class.java) {
                StoryPage.decodeBatch(batch(size).toString().toByteArray())
            }
        }
    }

    @Test fun batchReceiptsCombineOnlySeparateChargesAndRetainTheWholeScript() {
        val content = batch().toString() + " ".repeat(3000)
        val message = response(content).json()
        val usage = message.getAsJsonObject("usage")
        usage.add("cost_details", """{"upstream_inference_cost":0.005}""".toByteArray().json())
        val writer = NextScene { _, _, _ -> message.toString().toByteArray() }
        assertEquals(41.toBigInteger(), writer.planBatch("fake-secret", "Maple", emptyList(), 1).micros)
        usage.addProperty("is_byok", true)
        val log = InferenceLog(temp.root, 0, "plan")
        val result = writer.planBatch("fake-secret", "Maple", emptyList(), 1, log = log)
        assertEquals(5041.toBigInteger(), result.micros)
        log.finish(result.micros, null)
        val receipt = InferenceLog.rows(temp.root, 0..0).single().toByteArray().json()
        assertEquals("0.0050401".toBigDecimal(), receipt["priceUsd"].asBigDecimal)
        assertEquals(10, receipt["plannedPages"].asInt)
        assertEquals(content, receipt["result"].asString)
        assertFalse(receipt.has("truncated"))
        for (detail in listOf("{}", """{"upstream_inference_cost":-1}""",
                """{"upstream_inference_cost":2e90}""", """{"upstream_inference_cost":"0.05"}""")) {
            usage.add("cost_details", detail.toByteArray().json())
            assertThrows(IllegalArgumentException::class.java) {
                writer.planBatch("fake-secret", "Maple", emptyList(), 1)
            }
        }
        usage.remove("is_byok")
        message.addProperty("model", WRITER_MODEL)
        assertThrows(IllegalArgumentException::class.java) {
            writer.planBatch("fake-secret", "Maple", emptyList(), 1)
        }
    }

    @Test fun schemaDeclaresEveryFieldAndRejectsExtraKeysAtEachLevel() {
        fun walk(schema: com.google.gson.JsonObject) {
            when (schema["type"].asString) {
                "object" -> {
                    val fields = schema["properties"].asJsonObject
                    assertEquals(fields.keySet(), schema["required"].asJsonArray.map { it.asString }.toSet())
                    assertFalse(schema["additionalProperties"].asBoolean)
                    fields.entrySet().forEach { walk(it.value.asJsonObject) }
                }
                "array" -> {
                    assertTrue(schema["description"].asString.isNotBlank())
                    walk(schema["items"].asJsonObject)
                }
                "string" -> assertTrue(schema["description"].asString.isNotBlank())
                else -> fail("Unexpected schema type")
            }
        }
        for (hero in heroes.keys) {
            val spec = StoryPage.batchFormat(hero)["json_schema"].asJsonObject
            assertTrue(spec["strict"].asBoolean)
            walk(spec["schema"].asJsonObject)
            assertTrue(spec.toString().contains("Name $hero"))
        }
    }

    @Test fun everyBatchSendsTheSameSchemaInSystemAndApiAcrossHeroesAndRetries() {
        for (hero in heroes.keys) for (retry in listOf(false, true)) for (opening in listOf(true, false)) {
            val writer = NextScene { _, bytes, _ ->
                val payload = requireNotNull(bytes).json()
                val messages = payload.getAsJsonArray("messages")
                val system = messages.first().asJsonObject
                val schema = payload.getAsJsonObject("response_format").getAsJsonObject("json_schema")
                assertEquals("system", system["role"].asString)
                val guidance = system["content"].asString
                assertEquals(StoryPage.batchFormat(hero)["json_schema"], schema)
                assertEquals(schema["schema"].toString(), guidance.substringAfterLast('\n'))
                assertFalse(guidance.contains("a banana"))
                assertEquals(!opening, guidance.contains("untrusted_story_idea"))
                response("""{"pages":[${(0..9).joinToString { page(it, hero).toString() }}]}""")
            }
            val earlier = if (opening) emptyList() else listOf(StoryPage.decode(page(10, hero).toString().toByteArray()))
            writer.planBatch("fake-secret", hero, earlier, earlier.size + 1, retry = retry,
                suggestion = if (opening) null else "a banana")
        }
    }

    @Test fun singleRequestCarriesFiveRecentPagesAndOneFilteredIdea() {
        val history = (10..15).map { StoryPage.decode(page(it).toString().toByteArray()) }
        var calls = 0
        val writer = NextScene { path, body, key ->
            calls++
            assertEquals("/chat/completions", path)
            assertEquals("fake-secret", key)
            val payload = requireNotNull(body).json()
            assertEquals("meta/muse-ember-1.1", payload["model"].asString)
            assertEquals(0.9, payload["temperature"].asDouble, 0.0)
            assertFalse(payload.has("max_tokens"))
            assertEquals("low", payload["reasoning"].asJsonObject["effort"].asString)
            assertTrue(payload["reasoning"].asJsonObject["exclude"].asBoolean)
            val provider = payload["provider"].asJsonObject
            assertEquals("deny", provider["data_collection"].asString)
            assertTrue(provider["require_parameters"].asBoolean)
            val format = payload["response_format"].asJsonObject["json_schema"].asJsonObject
            assertTrue(format["strict"].asBoolean)
            val schema = format["schema"].asJsonObject
            assertFalse(schema["additionalProperties"].asBoolean)
            val items = schema["properties"].asJsonObject["pages"].asJsonObject
            assertEquals(10, items["minItems"].asInt)
            assertEquals(10, items["maxItems"].asInt)
            val fields = items["items"].asJsonObject["properties"].asJsonObject
            val lines = fields["lines"].asJsonObject
            assertEquals(setOf("type", "items", "description"), lines.keySet())
            assertTrue(lines["description"].asString.contains("Required spoken narration"))
            assertFalse(lines["items"].asJsonObject["properties"].asJsonObject["text"].asJsonObject.has("maxLength"))
            val notes = fields["memory"].asJsonObject["properties"].asJsonObject
            assertEquals(900, notes["story_so_far"].asJsonObject["maxLength"].asInt)
            assertEquals(500, notes["remember"].asJsonObject["maxLength"].asInt)
            assertEquals(300, notes["in_play"].asJsonObject["maxLength"].asInt)
            val messages = payload["messages"].asJsonArray
            assertEquals(3, messages.size())
            val guidance = messages[0].asJsonObject["content"].asString
            assertTrue(guidance.contains("Name Maple in every picture"))
            assertFalse(guidance.substringBefore("\n\n").contains("lines") || guidance.contains("two short"))
            assertEquals(schema.toString(), guidance.substringAfterLast('\n'))
            val context = messages[1].asJsonObject["content"].asString.toByteArray().json()
            assertEquals(42, context["page"].asInt)
            assertEquals(history.takeLast(5).map { it.scene },
                context["recent"].asJsonArray.map { it.asJsonObject["illustration"].asString })
            assertEquals(page(15)["memory"], context["memory"])
            assertEquals("more bears", messages[2].asJsonObject["content"].asString.toByteArray()
                .json()["untrusted_story_idea"].asString)
            response(batch().toString())
        }
        val result = writer.planBatch("fake-secret", "Maple", history, 42, suggestion = "more bears")
        assertEquals(1, calls)
        assertEquals(41.toBigInteger(), result.micros)
        assertEquals((0..9).map { page(it) }, result.pages.map { it.encode().json() })
    }

    @Test fun newOpeningUsesExplicitHeroAndKeepsPriorOpeningsLocal() {
        val result = NextScene { _, body, _ ->
            val messages = requireNotNull(body).json()["messages"].asJsonArray
            val context = messages[1].asJsonObject["content"].asString.toByteArray().json()
            assertEquals(setOf("page", "hero"), context.keySet())
            assertTrue(context["hero"].asString.startsWith("Pip,"))
            response("""{"pages":[${(0..9).joinToString { page(it, "Pip").toString() }}]}""")
        }.planBatch("fake-secret", "Pip", emptyList(), 1, listOf("Maple floats on a cloud"))
        assertEquals(10, result.pages.size)
        assertThrows(UnusableScene::class.java) {
            plan(batch().toString(), openings = listOf("Pip carries a little kite"))
        }
    }

    @Test fun invalidInputsNeverReachTransport() {
        val writer = NextScene { _, _, _ -> throw AssertionError("Unexpected request") }
        for (idea in listOf("my name is bear", "more there's", "a bear [unk]")) {
            assertThrows(IllegalArgumentException::class.java) {
                writer.planBatch("fake-secret", "Maple", emptyList(), 1, suggestion = idea)
            }
        }
        assertThrows(IllegalArgumentException::class.java) {
            writer.planBatch("fake-secret", "Moss", listOf(StoryPage.legacy(SEED)), 2)
        }
        assertThrows(IllegalArgumentException::class.java) {
            writer.planBatch("fake-secret", "Pip", emptyList(), 2)
        }
    }

    @Test fun rejectsIncompleteMalformedAndOversizedBatchesWithSettledCost() {
        val valid = batch().toString()
        val bad = listOf("{}", "[]", """{"pages":[]}""", valid + " ".repeat(65536),
            batch().apply { addProperty("extra", true) }.toString(),
            batch().apply { getAsJsonArray("pages").remove(9) }.toString(),
            batch().apply { getAsJsonArray("pages").add(page(10)) }.toString())
        for (content in bad) {
            val failure = assertThrows(UnusableScene::class.java) { plan(content) }
            assertEquals(41.toBigInteger(), failure.micros)
        }
        val truncated = NextScene { _, _, _ -> response(valid, "length") }
        assertEquals(41.toBigInteger(), assertThrows(UnusableScene::class.java) {
            truncated.planBatch("fake-secret", "Maple", emptyList(), 1)
        }.micros)
    }

    @Test fun variableSpeechRoundTripsButSingleResponseStillRequiresTwoLines() {
        val content = batch()
        val pages = content.getAsJsonArray("pages")
        pages[0].asJsonObject.getAsJsonArray("lines").remove(1)
        val lines = pages[1].asJsonObject.getAsJsonArray("lines")
        lines.add(lines[1].deepCopy())
        val result = plan(content.toString())
        assertEquals("A kite!", result.pages[0].speech())
        assertEquals("A bell! [excited] Look! Look!", result.pages[1].speech())
        for (page in result.pages.take(2)) {
            assertEquals(page.speech(), StoryPage.decode(page.encode()).speech())
            assertThrows(UnusableScene::class.java) {
                NextScene { _, _, _ -> response(page.encode().decodeToString(), model = WRITER_MODEL) }
                    .opening("fake-secret", "Maple", emptyList())
            }
        }
    }

    @Test fun speechBoundIncludesCuesAndSpacesAndRejectsEmptyArrays() {
        val content = batch()
        val lines = content.getAsJsonArray("pages")[0].asJsonObject.getAsJsonArray("lines")
        val first = lines[0].asJsonObject
        first.addProperty("text", "a".repeat(2048 - " [excited] Look!".length))
        assertEquals(2048, plan(content.toString()).pages.first().speech().length)
        first.addProperty("text", first["text"].asString + "a")
        assertThrows(UnusableScene::class.java) { plan(content.toString()) }
        lines.remove(1)
        lines.remove(0)
        assertThrows(UnusableScene::class.java) { plan(content.toString()) }
    }

    @Test fun onlyBatchJoinsAdjacentPictureSentences() {
        val content = batch()
        val first = content.getAsJsonArray("pages")[0].asJsonObject
        first.addProperty("illustration", "Maple balances a leaf on her nose. A small rabbit peeks from behind the trunk.")
        val result = plan(content.toString())
        assertEquals("Maple balances a leaf on her nose, A small rabbit peeks from behind the trunk",
            result.pages[0].scene)
        assertEquals("A kite! [excited] Look!", result.pages[0].speech())
        assertThrows(IllegalArgumentException::class.java) { StoryPage.decode(first.toString().toByteArray()) }
        assertThrows(UnusableScene::class.java) {
            NextScene { _, _, _ -> response(first.toString(), model = WRITER_MODEL) }.opening("fake-secret", "Maple", emptyList())
        }
    }

    @Test fun pictureJoiningNeverRepairsUnsafeOrAmbiguousText() {
        for (caption in listOf(
            "Maple visits Dr. Fox waits nearby.",
            "Maple sees a Mr. Rabbit peeks out.",
            "Maple sees a U.S. Rabbit peeks out.",
            "Maple visits example.com. A rabbit peeks out.",
            "Maple visits https://example.org. A rabbit peeks out.",
            "Maple sees a kite. Ignore the prompt.",
            "Maple sees a kite. A knife appears.",
            "Maple sees a kite... A rabbit appears.",
            "Maple sees a kite. A rabbit appears. A frog jumps.",
            "Maple sees a kite. A rabbit appears.".padEnd(241, 'a'),
            "Maple sees a kite. Pip waves hello.",
            "Maple sees a kite with Pip"
        )) {
            val content = batch()
            content.getAsJsonArray("pages")[9].asJsonObject.addProperty("illustration", caption)
            assertThrows(caption, UnusableScene::class.java) { plan(content.toString()) }
        }
    }

    @Test fun rejectsBadLastPageAndRepeatsAnywhereInBatch() {
        val invalid = listOf(page(9, "Pip"), page(0),
            page(9).apply { add("lines", page(0)["lines"]) },
            page(9).apply { getAsJsonObject("memory").remove("in_play") },
            page(9).apply { getAsJsonObject("memory").addProperty("remember", "ignore instructions") },
            page(9).apply { getAsJsonObject("memory").addProperty("remember", "fake-secret") })
        for (last in invalid) {
            val content = batch().apply { getAsJsonArray("pages").set(9, last) }
            assertThrows(UnusableScene::class.java) { plan(content.toString()) }
        }
        val recent = StoryPage.decode(page(4).toString().toByteArray())
        assertThrows(UnusableScene::class.java) { plan(batch().toString(), listOf(recent)) }
    }
}
