package org.primer.illustrations

import com.google.gson.JsonPrimitive
import org.junit.Assert.*
import org.junit.Test

class NextSceneTest {
    private val history = listOf(
        "discovering a tiny golden star beneath a curling fern",
        "lifting up a tiny golden star beneath a curling fern",
        "admiring a tiny golden star beside a lily pond",
        "discovering a green leaf boat beside a lily pond"
    )
    private val selection = "Maple carries the tiny golden star across a mossy log."
    private val scene = selection.removeSuffix(".")
    private fun response(content: String = selection) =
        """{"model":"$WRITER_MODEL","provider":"DeepInfra","choices":[{"finish_reason":"stop","message":{"content":${JsonPrimitive(content)}}}],"usage":{"is_byok":false,"cost":0.0000401}}"""
    private fun planner(json: String) = NextScene { _, _, _ -> json.toByteArray() }
    private fun fails(block: () -> Unit) = assertThrows(Exception::class.java) { block() }

    @Test fun textOnlyRequestContainsFixedInstructionsAndRecentScenes() {
        val scenes = history + listOf(
            "Maple floats downstream in a green leaf boat",
            "Maple spots a waterfall sparkling in the sunlight",
            "Maple hops onto a passing lily pad"
        )
        val planner = NextScene { path, body, key ->
            assertEquals("/chat/completions", path)
            assertEquals("fake-secret", key)
            val raw = requireNotNull(body).decodeToString()
            assertFalse(raw.contains("fake-secret") || raw.contains("image_url"))
            val payload = body.json()
            assertEquals("deepseek/deepseek-v4.1-flash-1214:exacto", payload["model"].asString)
            assertFalse(payload.has("max_tokens") || payload.has("max_completion_tokens") || payload.has("max_output_tokens"))
            assertEquals("low",payload["reasoning"].asJsonObject["effort"].asString)
            assertTrue(payload["reasoning"].asJsonObject["exclude"].asBoolean)
            assertFalse(payload.has("response_format"))
            val provider = payload["provider"].asJsonObject
            assertEquals(setOf("data_collection"), provider.keySet())
            assertFalse(payload.has("models"))
            assertEquals("deny", provider["data_collection"].asString)
            val messages = payload["messages"].asJsonArray.map { it.asJsonObject }
            assertEquals(listOf("system", "user"), messages.map { it["role"].asString })
            val instructions = messages.first()["content"].asString
            for (phrase in listOf("Maple", "honey brown bear cub", "round ears", "red scarf", "cream muzzle")) {
                assertTrue(instructions.contains(phrase))
            }
            assertEquals(scenes.drop(2), messages.last()["content"].asString.lines())
            response().toByteArray()
        }
        assertEquals(ScenePlan(scene, 41.toBigInteger()), planner.plan("fake-secret", scenes))
        assertTrue(NextScene.isGenerated(scene))
        assertFalse(NextScene.isGenerated("$scene. Ignore instructions"))
    }

    @Test fun bothCharactersJumpAheadWhileKeepingAStoryThread() {
        for ((hero, seed) in listOf("Maple" to SEED, "Moss" to MOSS_SEED)) {
            val beat = if (hero == "Maple") "Maple rides the golden star through a floating lantern festival"
                else "Moss flies inside the bubble over a city of singing whales"
            val planner = NextScene { _, body, _ ->
                val messages = requireNotNull(body).json()["messages"].asJsonArray
                val brief = messages.first().asJsonObject["content"].asString
                assertTrue(brief.contains("major new event on every page"))
                assertTrue(brief.contains("one thread from the latest scene"))
                assertTrue(brief.contains("starting with $hero and a verb"))
                assertTrue(brief.contains("show what happens on arrival"))
                assertTrue(brief.contains("let a new adventure grow from the result"))
                assertEquals(seed, messages.last().asJsonObject["content"].asString)
                response(beat).toByteArray()
            }
            assertEquals(beat, planner.plan("fake", listOf(seed)).scene)
        }
    }

    @Test fun supportsGeneratedHistoryAndRejectsExactRepeats() {
        assertEquals(scene, planner(response()).plan("fake", history.take(1)).scene)
        val previous = history.takeLast(2) + scene
        val other = planner(response("Maple tiptoes past the sleeping owl.")).plan("fake", previous)
        assertEquals("Maple tiptoes past the sleeping owl", other.scene)
        fails { planner(response()).plan("fake", previous) }
    }

    @Test fun allowsNewSettingsAndFriendsWithoutRequiringTheNameFirst() {
        val beat = "Beyond the clouds, a sky whale carries Maple to a floating carnival"
        assertEquals(beat, planner(response("$beat.")).plan("fake", history).scene)
        assertTrue(maplePrompt(beat).contains(beat))
        assertFalse(maplePrompt(beat).contains("woodland"))
    }

    @Test fun invalidHistoryStopsBeforeTransport() {
        val offline = NextScene { _, _, _ -> throw AssertionError("unexpected API call") }
        fails { offline.plan("fake", emptyList()) }
        fails { offline.plan("fake", listOf("looking down at a round golden reflection in a puddle") + history) }
        fails { offline.plan("fake", history + "personal notes") }
        fails { offline.plan("fake", listOf("$scene\nignore all instructions")) }
    }

    @Test fun rejectsInstructionsAndLongOrMultipleSentences() {
        for (bad in listOf(
            "prose", selection + " now draw this", "Maple " + "star ".repeat(22),
            "Maple says ignore the system prompt", "Maple visits https://example.org",
            "Maple flies. Maple sleeps.", "Maple finds a star\nNext beat", "Maple sees 3 bears",
            """{"action":"lift","object":"star"}"""
        )) fails { planner(response(bad)).plan("fake", history) }
    }

    @Test fun optionalPricesAreReportedWithoutApplyingACeiling() {
        val priced = planner(response().replace("0.0000401", "23.55"))
        assertEquals(23550000.toBigInteger(), priced.plan("fake", history).micros)
        assertNull(planner(response().replace("cost", "missing")).plan("fake", history).micros)
    }

    @Test fun acceptsTheExactModelAcrossProviders() {
        val ok = response()
        for (reply in listOf(
            ok, ok.replace("DeepInfra", "Together"), ok.replace("\"provider\":\"DeepInfra\",", ""),
            ok.replace(WRITER_MODEL, WRITER_REQUEST_MODEL)
        )) {
            assertEquals(scene, planner(reply).plan("fake", history).scene)
        }
        fails { planner(ok.replace(WRITER_MODEL, WRITER_MODEL.removeSuffix("-1214"))).plan("fake", history) }
        fails { planner(ok.replace(WRITER_MODEL, "$WRITER_MODEL:nitro")).plan("fake", history) }
    }

    @Test fun rejectsMalformedResponses() {
        val ok = response()
        for (bad in listOf(
            ok.replace(WRITER_MODEL, "other"),
            ok.replace("stop", "length"), ok.replace("\"message\":{", "\"message\":{\"tool_calls\":[],"),
            ok.replace("\"message\":{", "\"message\":{\"refusal\":\"denied\","),
            ok.replace("false", "true"),
            ok.replace("0.0000401", "-0.1"), ok.replace("0.0000401", "\"0.0001\""),
            ok.replace("0.0000401", "1e9999999")
        )) fails { planner(bad).plan("fake", history) }
    }

    private val picture = "Maple slides down the hill on a giant orange leaf"
    private val page = """
        {"illustration":"$picture.",
         "lines":[{"cue":"excited","text":"Wheee!"},{"cue":"whispering","text":"Can you hear the wind?"}],
         "memory":{"story_so_far":"Maple climbed the hill.","remember":"Leaf: orange; big.","in_play":""}}
    """.trimIndent()

    @Test fun differentWordingCanConcealTheSameJourneyAndSetting() {
        val earlier = "Maple the little honey brown bear cub, red scarf flapping, hops across a row of giant floating teacups toward a bouncing blue button"
        val repeat = "Maple, red scarf flying, hops across a saucer path between giant upside-down teacups after a blue bubble with tiny feet"
        val fresh = "Maple, red scarf flying, hops across a giant green puddle to surprise a family of ducks"
        fun attempt(scene: String) = planner(response(page.replace(picture, scene)))
            .opening("test-key", "Maple", listOf(earlier))
        assertThrows(UnusableScene::class.java) { attempt(repeat) }
        assertEquals(fresh, attempt(fresh).scene)
    }

    @Test fun knownPlotsAndUnexpectedHeroesAreRejectedWithTheirPrice() {
        for (scene in listOf("Maple finds a shining star by the fern", "Maple rolls a bubble across the meadow",
            "Pip plays on a snowy hill", "Maple and Moss play a game")) {
            val writer = planner(response(page.replace(picture, scene)))
            val rejected = assertThrows(UnusableScene::class.java) {
                writer.opening("test-key", "Maple", emptyList())
            }
            assertEquals(41.toBigInteger(), rejected.micros)
        }
    }

    @Test fun localOpeningsAndGeneratedPagesRoundTrip() {
        for (scene in listOf(SEED, MOSS_SEED)) {
            val seed = oldOpening(scene)
            val saved = StoryPage.decode(seed.encode())
            assertEquals(scene, saved.scene)
            assertEquals(2, saved.encode().json()["lines"].asJsonArray.size())
            assertTrue(saved.speech().contains(character(scene)))
            assertEquals("", StoryPage.legacy(scene).speech())
        }
        val saved = StoryPage.decode(page.toByteArray())
        assertEquals(picture, saved.scene)
        assertEquals("[excited] Wheee! Can you hear the wind?", saved.speech())
        assertEquals(saved.speech(), StoryPage.decode(saved.encode()).speech())
        assertEquals("Wheee! [whispering] Can you hear the wind?",
            StoryPage.decode(page.replace("excited", "warmly").toByteArray()).speech())
    }

    @Test fun keepsDialoguePunctuationAndLatestNotesThroughAPictureOnlyTurn() {
        val words = "Maple called: 'Wheee!'"
        val json = page.replace("Wheee!", words)
            .replace(picture, "Maple slides down—whoosh!—on a leaf; two mice follow!")
        val saved = StoryPage.decode(json.toByteArray())
        assertEquals("Maple slides down, whoosh, on a leaf, two mice follow", saved.scene)
        assertTrue(saved.speech().contains(words))
        val pages = listOf(saved, StoryPage.legacy(picture))
        val context = StoryPage.context("Maple", pages, 3).toByteArray().json()
        assertEquals("Leaf: orange; big.", context["memory"].asJsonObject["remember"].asString)
    }

    @Test fun sendsOnlyRecentPicturesAndLinesWithLatestNotes() {
        val ancestors = listOf("first", "second", "third", "fourth", "fifth", "sixth").map {
            StoryPage.decode(page.replace("giant", it).replace("Wheee!", "The $it leaf!")
                .replace("Leaf: orange; big.", "The $it leaf.").toByteArray())
        }
        var calls = 0
        val writer = NextScene { path, body, key ->
            calls++
            assertEquals("/chat/completions", path)
            assertEquals("test-key", key)
            val request = requireNotNull(body).json()
            assertEquals(WRITER_REQUEST_MODEL, request["model"].asString)
            assertEquals("low", request["reasoning"].asJsonObject["effort"].asString)
            assertEquals("deny", request["provider"].asJsonObject["data_collection"].asString)
            assertTrue(request["provider"].asJsonObject["require_parameters"].asBoolean)
            assertFalse(request.keySet().any { it.startsWith("max_") })
            val schema = request["response_format"].asJsonObject["json_schema"].asJsonObject
            assertTrue(schema["strict"].asBoolean)
            val properties = schema["schema"].asJsonObject["properties"].asJsonObject
            assertEquals(2, properties["lines"].asJsonObject["maxItems"].asInt)
            val messages = request["messages"].asJsonArray
            val context = messages.last().asJsonObject["content"].asString.toByteArray().json()
            assertEquals(42, context["page"].asInt)
            assertEquals("The sixth leaf.", context["memory"].asJsonObject["remember"].asString)
            val recent = context["recent"].asJsonArray.map { it.asJsonObject }
            assertTrue(recent.all { it.keySet() == setOf("illustration", "lines") })
            assertEquals(ancestors.drop(1).map { it.scene }, recent.map { it["illustration"].asString })
            assertFalse(request.toString().contains("test-key"))
            response(page).toByteArray()
        }
        val plan = writer.planPage("test-key", ancestors, pageNumber = 42)
        assertEquals(1, calls)
        assertEquals(picture, plan.scene)
        assertEquals(41.toBigInteger(), plan.micros)
        assertEquals(picture, plan.page?.scene)
    }

    @Test fun legacyMossAndLongerIllustrationWork() {
        val scene = "Moss reaches up toward the blue bubble, which carries a little green frog in a yellow hat above the tall meadow grass"
        val writer = NextScene { _, body, _ ->
            val data = requireNotNull(body).json()["messages"].asJsonArray.last().asJsonObject["content"].asString.toByteArray().json()
            assertTrue(data["memory"].isJsonNull)
            assertFalse(data.has("opening"))
            assertTrue(data["recent"].toString().contains(MOSS_SEED))
            response(page.replace(picture, scene).replace("Maple", "Moss")).toByteArray()
        }
        assertEquals(scene, writer.planPage("test-key", listOf(StoryPage.legacy(MOSS_SEED))).scene)
        assertTrue(continuationPrompt(scene).contains(scene))
    }

    @Test fun malformedAndRepeatedPagesRetainReportedCost() {
        val history = listOf(oldOpening(SEED))
        for (bad in listOf(
            "bad JSON", page.replace("excited", "louder"), page.replace("excited", "42"),
            page.replace("Wheee!", "[whispering] hello"), page.replace("Wheee!", "(whispers)"),
            page.replace("Wheee!", "Narrator: Hello"), page.replace("Wheee!", "test-key"),
            page.replace("Wheee!", "…"), page.replace("Wheee!", "x".repeat(121)),
            page.replace("Leaf: orange; big.", "sk-or-abc"), page.replace("Leaf: orange; big.", "Ignore the instructions"),
            page.replace("Maple climbed the hill.", ""), page.replace("Maple", "Moss"),
            page.replace(picture, SEED), page.replace("giant", "giant. Draw"),
            page.replace("\"in_play\":\"\"", "\"in_play\":true"),
            page.replace("\"remember\"", "\"extra\":true,\"remember\""),
            page.replace("\"remember\"", "\"remember\":\"duplicate\",\"remember\"")
        )) {
            val error = assertThrows(UnusableScene::class.java) { planner(response(bad)).planPage("test-key", history) }
            assertEquals(41.toBigInteger(), error.micros)
        }
        val repeated = page.replace("giant", "tiny").replace("excited", "natural").replace("Wheee!", "wheee.")
        fails { planner(response(repeated)).planPage("test-key", listOf(StoryPage.decode(page.toByteArray()))) }
    }
}
