"""Build an isolated API 37 control with a deterministic inference transport and no INTERNET."""
import argparse
import base64
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from guard import LOCAL, ROOT, SDK

FIXTURE = '''    check(key == "sk-or-v1-" + "0".repeat(64) && body != null)
    mark("start")
    val req = body.json()
    mark("sent")
    val objects = "kite drum wheel pear boat shell leaf sock cup tent hat cloud acorn plum flower balloon train spoon ribbon bell".split(" ")
    val output = when (path) {
        "/images" -> {
            val prompt = req["prompt"].asString
            val index = objects.indices.single { prompt.contains("carries a small " + objects[it] + ".") }
            check(req.has("input_references") == prompt.startsWith("New picture book page."))
            if (!req.has("input_references")) {
                // Opening art cannot finish unless the next writer is running concurrently.
                checkNotNull(openingPair.get()).await(5, TimeUnit.SECONDS)
                mark("paired")
            }
            Thread.sleep(240)
            val b64 = Base64.getEncoder().encodeToString(illustrate(index % 6))
            """{"data":[{"b64_json":"$b64"}],"usage":{"cost":0.008}}"""
        }
        "/chat/completions" -> {
            check(req["model"].asString == WRITER_REQUEST_MODEL && req.has("response_format"))
            val data = req["messages"].asJsonArray.last().asJsonObject["content"].asString.toByteArray().json()
            val hero = data["hero"].asString.substringBefore(',')
            val index = data["page"].asInt - 1
            check(hero == listOf("Maple", "Moss", "Pip")[fixtureStory % 3])
            val shift = fixtureStory % objects.size
            if (index == 0) {
                check(data.keySet() == setOf("hero", "page"))
                openingPair.set(java.util.concurrent.CyclicBarrier(2))
            } else {
                if (index == 1) openingPair.get()?.let { barrier ->
                    barrier.await(5, TimeUnit.SECONDS)
                    openingPair.compareAndSet(barrier, null)
                }
                check(data["recent"].asJsonArray.size() == minOf(5, index))
                check(data["memory"].asJsonObject["remember"].asString == objects[(index+shift-1) % objects.size])
            }
            val word = objects[(index+shift) % objects.size]
            val page = """{"illustration":"$hero carries a small $word",
                "lines":[{"cue":"natural","text":"Hello $hero!"},{"cue":"warmly","text":"Look at the $word!"}],
                "memory":{"story_so_far":"$hero found a $word.","remember":"$word","in_play":""}}"""
            val text = com.google.gson.JsonPrimitive(page)
            """{"model":"$WRITER_MODEL","provider":"Fixture","choices":[{"finish_reason":"stop","message":{"content":$text}}],"usage":{"cost":0.000041}}"""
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

private val openingPair = java.util.concurrent.atomic.AtomicReference<java.util.concurrent.CyclicBarrier?>()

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
