"""Build an isolated API 37 control with a deterministic inference transport and no INTERNET."""
import argparse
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
    val output = when (path) {
        "/images" -> {
            Thread.sleep(2200)
            val prompt = req["prompt"].asString
            val scene = when {
                prompt.contains("river of floating bubbles") -> 5
                prompt.contains("Moss") -> 4
                prompt.contains("blue balloon") -> 2
                prompt.contains("red balloon") -> 1
                else -> 0
            }
            val b64 = Base64.getEncoder().encodeToString(illustrate(scene))
            """{"data":[{"b64_json":"$b64"}],"usage":{"cost":0.008}}"""
        }
        "/chat/completions" -> {
            val prior = req["messages"].asJsonArray.last().asJsonObject["content"].asString.lines().last()
            val color = if (prior.contains("red balloon")) "blue" else "red"
            val scene = if (prior.contains("Moss")) "Moss hops across a river of floating bubbles."
                else "Maple follows a $color balloon into a new land."
            """{"model":"$WRITER_MODEL","provider":"DeepInfra","choices":[{"finish_reason":"stop","message":{"content":"$scene"}}],"usage":{"cost":0.000041}}"""
        }
        else -> error("offline fixture received unexpected call")
    }
    mark("headers")
    mark("body")
    return output.toByteArray()
}

'''


def build(stock=False):
    out = LOCAL / 'do/connected'
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tree = Path(tmp) / 'android'
        shutil.copytree(ROOT / 'android', tree, ignore=shutil.ignore_patterns('build', '.gradle', '.kotlin'))
        shutil.copyfile(ROOT / 'Primer-Icon.png', tree.parent / 'Primer-Icon.png')
        shutil.copyfile(ROOT / 'Primer-Boot.png', tree.parent / 'Primer-Boot.png')
        router = tree / 'illustrations/src/main/java/org/primer/illustrations/Router.kt'
        code = router.read_text()
        router.write_text(code[:code.index('    mark("start")')] + FIXTURE +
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
