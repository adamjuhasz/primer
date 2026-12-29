"""Offline synthetic HOST test. Run from repo root with .local/speech/venv/bin/python."""
import hashlib
import json
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from vosk import KaldiRecognizer, Model, SetLogLevel

WORK = Path(".local/speech")
MODEL = WORK / "vosk-model-small-en-us-0.15"
SHA256 = "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498"
PHRASES = ("more bears", "I want a dinosaur with a banana", "no more bears", "make it rain", "")


def synthesize(phrase, rate):
    if not phrase:
        return bytes(32000)
    with tempfile.TemporaryDirectory(dir=WORK) as directory:
        audio = Path(directory) / "speech.aiff"
        subprocess.run(["say", "-v", "Samantha", "-r", str(rate), "-o", audio, phrase], check=True)
        return subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", audio, "-ac", "1", "-ar", "16000",
            "-f", "s16le", "pipe:1",
        ])


def recognize(model, pcm):
    recognizer = KaldiRecognizer(model, 16000)
    partials, segments, timings = [], [], []
    start = time.perf_counter()
    for offset in range(0, len(pcm), 3200):
        before = time.perf_counter()
        if recognizer.AcceptWaveform(pcm[offset:offset + 3200]):
            segments.append(json.loads(recognizer.Result())["text"])
        else:
            partial = json.loads(recognizer.PartialResult())["partial"]
            if partial and partials[-1:] != [partial]:
                partials.append(partial)
        timings.append((time.perf_counter() - before) * 1000)
    before = time.perf_counter()
    segments.append(json.loads(recognizer.FinalResult())["text"])
    end = time.perf_counter()
    print(f"audio={len(pcm)/32000:.2f}s partials={partials} max_chunk={max(timings):.1f}ms "
          f"finalize={(end-before)*1000:.1f}ms total={(end-start)*1000:.1f}ms")
    return " ".join(filter(None, segments))


def main():
    archive = WORK / f"{MODEL.name}.zip"
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise SystemExit("Model checksum mismatch")
    if not MODEL.exists():
        with zipfile.ZipFile(archive) as source:
            source.extractall(WORK)
    SetLogLevel(-1)
    start = time.perf_counter()
    model = Model(str(MODEL))
    print(f"model_load={(time.perf_counter()-start)*1000:.1f}ms")
    cases = [(phrase, 160) for phrase in PHRASES]
    cases.extend((phrase, 140) for phrase in ("more bears", "no more bears"))
    for phrase, rate in cases:
        result = recognize(model, synthesize(phrase, rate))
        print(f"wpm={rate} expected={phrase.lower()!r} final={result!r}")
        if not phrase and result:
            raise SystemExit("Unexpected speech on silence")


if __name__ == "__main__":
    main()
