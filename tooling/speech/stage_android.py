"""Stage only synthetic speech and the pinned model for the optional test APK."""
import hashlib
import shutil

from host_smoke import MODEL, SHA256, WORK, synthesize

archive = WORK / f"{MODEL.name}.zip"
with archive.open("rb") as source:
    if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
        raise SystemExit("Model checksum mismatch")

assets = WORK / "android-assets"
assets.mkdir(exist_ok=True)
shutil.copyfile(archive, assets / archive.name)
for name, phrase in (("dinosaur", "I want a dinosaur with a banana"),
                     ("bears", "more bears"), ("rain", "make it rain"), ("silence", "")):
    pcm = synthesize(phrase, 160)
    if not pcm or len(pcm) % 2:
        raise SystemExit("Invalid PCM")
    (assets / f"{name}.pcm").write_bytes(pcm + bytes(-len(pcm) % 1600))
