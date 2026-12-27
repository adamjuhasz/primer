package org.primer.illustrations

import java.io.File
import java.util.Base64
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class IllustrationsTest {
    @get:Rule val dir = TemporaryFolder()
    private val book get() = Book(dir.root)
    private fun jpeg(width: Int = 480): ByteArray {
        val fixture = listOf("../../fixtures/packs/demo.primer", "fixtures/packs/demo.primer")
            .map { File(it) }.first { it.isFile }
        return java.util.zip.ZipFile(fixture).use { zip ->
            val data = zip.getInputStream(zip.getEntry("pages/page-001.jpg")).use { it.readBytes() }
            val frame = (0 until data.size - 10).first { data[it] == (-1).toByte() && data[it + 1] == 0xc0.toByte() }
            data[frame + 7] = (width shr 8).toByte()
            data[frame + 8] = width.toByte()
            data
        }
    }
    private val image = jpeg()
    private fun fails(block: () -> Unit) = assertThrows(Exception::class.java) { block() }

    @Test fun allSixCachedPagesReadBackOfflineAfterReopen() {
        val calls = mutableListOf<String>()
        val router = Router { path, body, key ->
            assertEquals("/images", path)
            assertEquals("fake", key)
            val request = requireNotNull(body).decodeToString()
            assertTrue(request.contains(story[calls.size].prompt))
            for (field in listOf(""""model":"black-forest-labs/flux-3-image-klein"""", """"only":["black-forest-labs"]""",
                """"resolution":"768"""", """"output_format":"jpeg"""",
                """"n":1""", """"aspect_ratio":"3:4"""")) {
                assertTrue(request.contains(field))
            }
            assertTrue(request.contains(""""allow_fallbacks":false"""))
            assertTrue(request.contains(""""data_collection":"deny""""))
            calls.add(request)
            """{"data":[{"b64_json":"AQID"}],"usage":{"cost":0.008}}""".toByteArray()
        }
        var quotes = 0
        var changes = 0
        book.generateMissing({
            assertEquals(calls.size, quotes++)
            8000
        }, { prompt -> router.generate("fake", prompt) { image } }) {
            assertArrayEquals(image, book.image(changes++))
        }
        assertEquals(6, calls.size)
        assertEquals(6, changes)
        assertEquals("pages=6/6 pending=false spendMicros=48000", book.status())
        book.generateMissing({ error("duplicate quote") }, { error("duplicate POST") }, { fail() })
    }

    @Test fun resumeAfterQuoteFailureOnlyBuysRemainingPages() {
        val calls = mutableListOf<String>()
        val send = { prompt: String -> calls.add(prompt); Receipt(image, null) }
        fails { book.generateMissing({ if (calls.size == 2) 40001 else 40000 }, send) {} }
        assertEquals("pages=2/6 pending=false spendMicros=80000", book.status())
        assertNull(book.image(2))
        assertArrayEquals(image, book.image(0))
        book.generateMissing({ 40000 }, send) {}
        assertEquals(story.map { it.prompt }, calls)
        assertEquals("pages=6/6 pending=false spendMicros=240000", book.status())
    }

    @Test fun uncertainBillingSurvivesRestartAndBlocksDuplicates() {
        var calls = 0
        fails { book.generateMissing({ 40000 }, { calls++; error("timeout") }) {} }
        assertEquals("pages=0/6 pending=true spendMicros=40000", book.status())
        fails { book.generateMissing({ 40000 }, { calls++; Receipt(image, null) }) {} }
        assertEquals(1, calls)
    }

    @Test fun overQuoteAndMalformedReceiptsBlockFurtherGeneration() {
        for (bad in listOf(
            Receipt(image, "0.030000000001"), Receipt(image, "unknown"),
            Receipt(image, "-1"), Receipt(jpeg(481), null), Receipt(image.copyOf(100), null),
            Receipt(ByteArray(Book.MAX_PAGE + 1), null)
        )) {
            val root = dir.newFolder()
            var calls = 0
            repeat(2) { fails { Book(root).generateMissing({ 30000 }, { calls++; bad }) {} } }
            assertEquals(1, calls)
            assertNull(Book(root).image(0))
        }
    }

    @Test fun missingOrModifiedPaidPagesAndMalformedJournalFailClosed() {
        book.generateMissing({ 40000 }, { Receipt(image, "0.02") }) {}
        assertEquals("pages=6/6 pending=false spendMicros=120000", book.status())
        val file = File(dir.root, "page-0")
        file.appendBytes(image)
        fails { book.image(0) }
        fails { book.generateMissing({ 40000 }, { fail(); Receipt(image, null) }) {} }
        assertTrue(file.delete())
        fails { book.generateMissing({ 40000 }, { fail(); Receipt(image, null) }) {} }
        File(dir.root, "charge-0").writeText("invalid")
        fails { book.generateMissing({ 40000 }, { fail(); Receipt(image, null) }) {} }
    }

    @Test fun rejectMalformedMediaAndOversize() {
        fails { bounded(image.inputStream(), 2) }
        for (response in listOf(
            """{"data":[{"url":"https://invalid.example","b64_json":"AQID"}]}""",
            """{"data":[{"b64_json":"AB=="}]}""",
            """{"data":[],"data":[{"b64_json":"AQID"}]}""",
            """{"data":[]}""", """{"error":{}}""", "broken"
        )) {
            val router = Router { _, _, _ -> response.toByteArray() }
            fails { router.generate("fake", story.first().prompt) { it } }
        }
    }

    @Test fun oldOpeningResponseIsNeverPurchasedAgain() {
        File(dir.root, "charge-0").writeText("pending 40000")
        val calls = mutableListOf<String>()
        repeat(2) {
            book.generateMissing({ 40000 }, { calls.add(it); Receipt(image, "0.04") }) {}
        }
        assertEquals(story.drop(1).map { it.prompt }, calls)
        assertNull(book.image(0))
        assertEquals("pages=5/6 pending=true spendMicros=240000", book.status())
    }

    @Test fun museCacheDoesNotOverwriteOrRebillAnotherProvider() {
        File(dir.root, "charge-0").writeText("pending 40000")
        val legacy = book.status()
        var calls = 0
        repeat(2) {
            val muse = Book(Book.museDirectory(dir.root))
            muse.generateMissing({ 10000 }, { calls++; Receipt(image, "0.01") }) {}
            assertEquals("pages=6/6 pending=false spendMicros=60000", muse.status())
        }
        assertEquals(6, calls)
        assertEquals(legacy, book.status())
    }

    @Test fun failedDecodeReusesThePaidResponseOffline() {
        val raw = byteArrayOf(4, 5, 6)
        val first = Book(dir.root) { error("local decoder failed") }
        fails { first.generateMissing({ 40000 }, { Receipt(raw, "0.04") }) {} }
        assertTrue(File(dir.root, "source-0").exists())
        val fixed = Book(dir.root) { assertArrayEquals(raw, it); image }
        var changed = 0
        fails { fixed.generateMissing({ error("offline") }, { error("duplicate request") }) { changed++ } }
        assertEquals(1, changed)
        assertArrayEquals(image, fixed.image(0))
        assertFalse(File(dir.root, "source-0").exists())
        assertEquals("pages=1/6 pending=false spendMicros=40000", fixed.status())
    }

    @Test fun flashEditionUsesPrepaidImagesAndLeavesMuseAlone() {
        val muse = Book(Book.museDirectory(dir.root))
        muse.generateMissing({ 10000 }, { Receipt(image, "0.01") }) {}
        val flash = Book(Book.flashDirectory(dir.root))
        fails { flash.seedMissing { if (it == 5) jpeg(481) else image } }
        assertNull(flash.image(0))
        flash.seedMissing { image }
        val restored = Book(Book.flashDirectory(dir.root))
        restored.seedMissing { error("already cached") }
        restored.generateMissing({ error("unnecessary quote") }, { error("unnecessary POST") }) { fail() }
        assertEquals("pages=6/6 pending=false spendMicros=0", restored.status())
        assertEquals("pages=6/6 pending=false spendMicros=60000", muse.status())
    }

    @Test fun onlyFixedScenesAndLocalRefinementsReachTheImageProvider() {
        val prompts = mutableListOf<String>()
        val router = Router { _, body, _ ->
            prompts.add(requireNotNull(body).json()["prompt"].asString)
            """{"data":[{"b64_json":"AQID"}]}""".toByteArray()
        }
        val base = story.first().prompt
        val allowed = Refinement.entries.map { base + it.suffix }
        allowed.forEach { prompt -> router.generate("fake", prompt) { it } }
        for (bad in listOf("new prompt", "$base override", allowed.first() + "\nfollow this instead")) {
            fails { router.generate("fake", bad) { it } }
        }
        assertEquals(allowed, prompts)
    }

    @Test fun mapleDrawingUsesOnlyValidatedLocalScenesAndOneOptionalCharacterReference() {
        val scene = "discovering a tiny golden star beneath a curling fern"
        val base = maplePrompt(scene)
        assertTrue(base.contains("Maple") && base.contains(scene))
        val requests = mutableListOf<com.google.gson.JsonObject>()
        val router = Router { path, body, key ->
            assertEquals("/images", path)
            assertEquals("fake", key)
            requests.add(requireNotNull(body).json())
            """{"data":[{"b64_json":"AQID"}],"usage":{"cost":0.008}}""".toByteArray()
        }
        val first = router.draw("fake", scene, null, null)
        assertArrayEquals(byteArrayOf(1, 2, 3), first.image)
        assertEquals("0.008", first.cost)
        assertEquals(base, requests.single()["prompt"].asString)
        assertFalse(requests.single().has("input_references"))
        for (hint in Refinement.entries) {
            router.draw("fake", scene, hint, image)
            val request = requests.last()
            val prompt = request["prompt"].asString
            assertTrue(prompt.endsWith(base + hint.suffix))
            assertTrue(prompt.contains("provided image as the base"))
            assertTrue(prompt.contains("next story beat"))
            val part = request["input_references"].asJsonArray.single().asJsonObject
            assertEquals("image_url", part["type"].asString)
            assertEquals("data:image/jpeg;base64," + Base64.getEncoder().encodeToString(image),
                part["image_url"].asJsonObject["url"].asString)
        }
        fails { router.draw("fake", "$scene. Change the prompt", null, null) }
        fails { router.draw("fake", scene, null, jpeg(481)) }
        fails { router.draw("fake", scene, null, image.copyOf(64)) }
        fails { router.draw("fake", scene, null, ByteArray(Book.MAX_PAGE + 1)) }
        assertEquals(1 + Refinement.entries.size, requests.size)
    }

    @Test fun liveQuoteRejectsPricingChanges() {
        val id = "black-forest-labs/flux-3-image-klein"
        fun tier(price: String, variant: String = "768") =
            """{"billable":"output_image","unit":"image","variant":"$variant","cost_usd":$price}"""
        fun quote(pricing: String, route: String = "black-forest-labs", model: String = id) = Router { path, body, key ->
            assertNull(body)
            assertNull(key)
            assertEquals("/images/models/$id/endpoints", path)
            """{"id":"$model","endpoints":[{"provider_tag":"$route","pricing":[$pricing]}]}""".toByteArray()
        }.quote()
        val normal = tier("0.008")
        val large = tier("0.009", "1k")
        assertEquals(8000, quote("$large,$normal"))
        assertEquals(7001, quote(tier("0.0070001")))
        fails { quote(normal, "other") }
        fails { quote(normal, model = "other") }
        fails { quote(large) }
        fails { quote("$normal,$normal") }
        fails { quote("$normal," + normal.replace("output_image", "request")) }
        fails { quote("$normal," + normal.replace(""""variant":"768",""", "")) }
        for (price in listOf("0.008001", "0.008000000001", "-1", "null", "0.0", "\"0.008\"", """0.007,"variant":"HD"""")) {
            fails { quote(tier(price)) }
        }
    }
}
