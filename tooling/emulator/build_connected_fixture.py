"""Build an isolated API 37 control with a deterministic inference transport and no INTERNET."""
import argparse
import base64
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from guard import LOCAL, ROOT, SDK

FIXTURE = r'''    check(key == "sk-or-v1-" + "0".repeat(64) && body != null)
    mark("start")
    val req = body.json()
    mark("sent")
    val objects = "kite drum wheel pear boat shell leaf sock cup tent hat cloud acorn plum flower balloon train spoon ribbon bell basket ring star rose cart flag stone candle fish chair stick moon".split(" ")
    val output = when (path) {
        "/images" -> {
            val prompt = req["prompt"].asString
            check(req["model"].asString == "meta/muse-image-2" && req["n"].asInt == 1)
            check(req["aspect_ratio"].asString == "3:4" && req["resolution"].asString == "2K")
            val positions = listOf("Top left", "Top right", "Bottom left", "Bottom right")
            val panels = positions.map { position ->
                objects.indices.single { prompt.contains("$position: ") &&
                    prompt.substringAfter("$position: ").substringBefore('.').endsWith("carries a small " + objects[it]) }
            }
            val first = (panels.first() - fixtureStory % objects.size + objects.size) % objects.size
            check(panels == List(4) { (first + fixtureStory + it) % objects.size })
            fun sheet(start: Int): ByteArray {
                val bitmap = android.graphics.Bitmap.createBitmap(960, 1280, android.graphics.Bitmap.Config.ARGB_8888)
                try {
                    val canvas = android.graphics.Canvas(bitmap)
                    for (i in 0..3) {
                        val jpeg = illustrate((start + fixtureStory + i) % 6)
                        val cell = android.graphics.BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size)
                        try {
                            canvas.drawBitmap(cell, (i % 2) * 480f, (i / 2) * 640f, null)
                        } finally {
                            cell.recycle()
                        }
                    }
                    val stream = java.io.ByteArrayOutputStream()
                    check(bitmap.compress(android.graphics.Bitmap.CompressFormat.JPEG, 95, stream))
                    return stream.toByteArray()
                } finally {
                    bitmap.recycle()
                }
            }
            check(req.has("input_references") == (first != 0))
            if (first > 0) {
                val url = req["input_references"].asJsonArray.single().asJsonObject
                    .get("image_url").asJsonObject["url"].asString
                val previous = first - 1
                val cells = splitSheet(sheet(previous - previous % 4), SheetLayout.DEFAULT)
                check(url == "data:image/jpeg;base64," + Base64.getEncoder().encodeToString(cells[previous % 4]))
            }
            Thread.sleep(240)
            val b64 = Base64.getEncoder().encodeToString(sheet(first))
            """{"data":[{"b64_json":"$b64"}],"usage":{"cost":0.008}}"""
        }
        "/chat/completions" -> {
            check(BATCH_WRITER_MODEL == "meta/muse-ember-1.1" && req["model"].asString == BATCH_WRITER_MODEL)
            val reasoning = req["reasoning"].asJsonObject
            check(reasoning["effort"].asString == "low" && reasoning["exclude"].asBoolean)
            val provider = req["provider"].asJsonObject
            check(provider["data_collection"].asString == "deny" && provider["require_parameters"].asBoolean)
            val messages = req["messages"].asJsonArray
            check(messages.size() == 2 && messages[0].asJsonObject["role"].asString == "system")
            val system = messages[0].asJsonObject["content"].asString
            val data = messages[1].asJsonObject["content"].asString.toByteArray().json()
            val hero = data["hero"].asString.substringBefore(',')
            val index = data["page"].asInt - 1
            check(hero == listOf("Maple", "Moss", "Pip")[fixtureStory % 3])
            val format = req["response_format"].asJsonObject
            check(format == StoryPage.batchFormat(hero, 8))
            val contract = format["json_schema"].asJsonObject
            check(contract["strict"].asBoolean && contract["name"].asString == "pages")
            val schema = contract["schema"].asJsonObject
            check(system.endsWith("\n" + schema.toString()))
            val pages = schema["properties"].asJsonObject["pages"].asJsonObject
            check(pages["minItems"].asInt == 8 && pages["maxItems"].asInt == 8)
            val lines = pages["items"].asJsonObject["properties"].asJsonObject["lines"].asJsonObject
            check(!lines.has("minItems") && !lines.has("maxItems"))
            val shift = fixtureStory % objects.size
            fun word(n: Int) = objects[(n + shift) % objects.size]
            if (index == 0) {
                check(data.keySet() == setOf("hero", "page"))
            } else {
                val recent = data["recent"].asJsonArray
                check(recent.size() == minOf(5, index))
                for ((i, page) in recent.withIndex()) {
                    val expected = word(index - recent.size() + i)
                    check(page.asJsonObject["illustration"].asString == "$hero carries a small $expected")
                }
                check(data["memory"].asJsonObject["remember"].asString == word(index - 1))
            }
            val result = JsonArray()
            for (n in index until index + 8) {
                val item = word(n)
                val page = JsonObject()
                page.addProperty("illustration", "$hero carries a small $item")
                val spoken = JsonArray()
                fun line(cue: String, text: String) = spoken.add(JsonObject().apply {
                    addProperty("cue", cue)
                    addProperty("text", text)
                })
                if (n % 3 == 0) line("natural", "Hello $hero! Look at the $item!")
                else {
                    line("natural", "Hello $hero!")
                    line("warmly", "Look at the $item!")
                    if (n % 3 == 2) line("whispering", "Listen!")
                }
                page.add("lines", spoken)
                page.add("memory", JsonObject().apply {
                    addProperty("story_so_far", "$hero found a $item.")
                    addProperty("remember", item)
                    addProperty("in_play", "")
                })
                result.add(page)
            }
            val text = com.google.gson.JsonPrimitive(JsonObject().apply { add("pages", result) }.toString())
            mark("eight-pages")
            """{"model":"$BATCH_WRITER_MODEL","provider":"Fixture","choices":[{"finish_reason":"stop","message":{"content":$text}}],"usage":{"cost":0.000041}}"""
        }
        "/audio/speech" -> {
            check(req["response_format"].asString == "mp3" && req["input"].asString.startsWith("Hello "))
            return Base64.getDecoder().decode("SILENT_MP3")
        }
        else -> error("offline fixture received unexpected call")
    }
    mark("headers")
    mark("body")
    return output.toByteArray()
}

'''


def build(stock=False):
    # Headerless MPEG frames only. No voice samples or streaming sources.
    mp3 = subprocess.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
        'anullsrc=r=16000:cl=mono', '-t', '3.2', '-c:a', 'libmp3lame', '-b:a', '32k',
        '-write_xing', '0', '-id3v2_version', '0', '-f', 'mp3', 'pipe:1'])
    fixture = FIXTURE.replace('SILENT_MP3', base64.b64encode(mp3).decode('ascii'))
    out = LOCAL / 'do/connected'
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tree = Path(tmp) / 'android'
        shutil.copytree(ROOT / 'android', tree, ignore=shutil.ignore_patterns('build', '.gradle', '.kotlin'))
        shutil.copyfile(ROOT / 'Primer-Icon.png', tree.parent / 'Primer-Icon.png')
        shutil.copyfile(ROOT / 'Primer-Boot.png', tree.parent / 'Primer-Boot.png')
        router = tree / 'illustrations/src/main/java/org/primer/illustrations/Router.kt'
        # Use the copied book's journal ID only to make repeated resets distinct.
        book = router.with_name('MapleBook.kt')
        book.write_text(book.read_text().replace('timedRequest(path, body, key, mark)',
                                                 'timedRequest(path, body, key, mark, storyId)'))
        code = router.read_text().replace('mark: (String) -> Unit): ByteArray {',
                                          'mark: (String) -> Unit, fixtureStory: Int = 0): ByteArray {')
        code = code.replace('timedRequest(path, body, key) {}', 'timedRequest(path, body, key, {})')
        router.write_text(code[:code.index('    mark("start")')] + fixture +
                          code[code.index('internal fun ByteArray.json()'):])
        manifest = tree / 'illustrations/src/main/AndroidManifest.xml'
        manifest.write_text(manifest.read_text().replace(
            '<uses-permission android:name="android.permission.INTERNET" />', ''))
        if stock:
            for asset in ['contracts/TEST.der', 'fixtures/packs/demo.primer']:
                (tree.parent / asset).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / asset, tree.parent / asset)
        app = tree / 'app/src/connectedOs/AndroidManifest.xml'
        app.write_text(app.read_text().replace('<application ', '<application android:testOnly="true" '))
        variant = 'Lab' if stock else 'Os'
        subprocess.run([ROOT / 'android/gradlew', '-p', tree, '--offline',
                        ':app:assembleConnected' + variant], check=True)
        outputs = tree / 'app/build/outputs/apk'
        source = outputs / ('connectedLab/app-connectedLab.apk' if stock else
                            'connectedOs/app-connectedOs-unsigned.apk')
        tools = SDK / 'build-tools/35.0.0'
        badging = subprocess.check_output([tools / 'aapt', 'dump', 'badging', source])
        with ZipFile(source) as apk:
            dex = apk.read('classes.dex')
            if b'uses-permission:' in badging or b'openrouter.ai' in dex or b'offline fixture received' not in dex:
                raise ValueError('Transport isolation failed')
        if stock:
            shutil.copyfile(source, out / 'StockFixture.apk')
            return
        subprocess.run([tools / 'apksigner', 'sign', '--ks', LOCAL / 'android/debug.keystore',
                        '--ks-pass', 'pass:android', '--out', out / 'PrimerFixture.apk', source], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stock', action='store_true', help='Build the two-process connectedLab fixture')
    build(parser.parse_args().stock)
