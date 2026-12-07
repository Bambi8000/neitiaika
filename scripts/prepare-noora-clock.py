"""Luo uudelleenkäytettävä Noora-kellosanasto. Verkkoa käytetään vain valmistelussa."""

import array
import asyncio
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import tempfile
import wave

import edge_tts
import miniaudio

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from neitiaika import finnish_number
from speech_local import fragment_texts
from calendar_speech import date_fragment_texts
from weather import weather_fragment_texts

LIBRARY = PROJECT / ".local/voices/noora-clock-v1"


def trim(samples):
    audible = [i for i, sample in enumerate(samples) if abs(sample) > 150]
    if not audible:
        raise ValueError("Ääninäyte on tyhjä.")
    first = max(0, audible[0] - round(24000 * 0.015))
    last = min(len(samples), audible[-1] + round(24000 * 0.04) + 1)
    return array.array("h", (round(value * 0.1) for value in samples[first:last]))


def valid(path):
    try:
        with wave.open(str(path), "rb") as wav:
            return (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 24000) and wav.getnframes() > 0
    except (OSError, EOFError, wave.Error):
        return False


async def main():
    LIBRARY.mkdir(parents=True, exist_ok=True)
    try:
        previous_files = json.loads((LIBRARY / "manifest.json").read_text())["files"]
        if not isinstance(previous_files, dict):
            previous_files = {}
    except (OSError, ValueError, KeyError, TypeError):
        previous_files = {}
    texts = {**fragment_texts([finnish_number(i) for i in range(60)]), **date_fragment_texts(), **weather_fragment_texts()}
    semaphore = asyncio.Semaphore(2)
    completed = 0

    async def create(name, text):
        nonlocal completed
        target = LIBRARY / (name + ".wav")
        async with semaphore:
            previous = previous_files.get(target.name, {})
            if not isinstance(previous, dict):
                previous = {}
            reusable = (valid(target) and previous.get("text") == text
                        and previous.get("sha256") == hashlib.sha256(target.read_bytes()).hexdigest())
            if not reusable:
                for attempt in range(3):
                    try:
                        with tempfile.TemporaryDirectory(prefix=".prepare-", dir=LIBRARY) as directory:
                            mp3 = Path(directory) / "speech.mp3"
                            await asyncio.wait_for(edge_tts.Communicate(text, "fi-FI-NooraNeural").save(str(mp3)), timeout=15)
                            decoded = miniaudio.decode_file(str(mp3), output_format=miniaudio.SampleFormat.SIGNED16,
                                                            nchannels=1, sample_rate=24000)
                            samples = trim(decoded.samples)
                            if sys.byteorder != "little":
                                samples.byteswap()
                            wav_path = Path(directory) / "speech.wav"
                            with wave.open(str(wav_path), "wb") as wav:
                                wav.setnchannels(1)
                                wav.setsampwidth(2)
                                wav.setframerate(24000)
                                wav.writeframes(samples.tobytes())
                            wav_path.replace(target)
                        break
                    except Exception:
                        if attempt == 2:
                            raise
                        await asyncio.sleep(2 * (attempt + 1))
                await asyncio.sleep(0.25)
            completed += 1
            print(f"{completed}/{len(texts)} valmis: {name}", flush=True)

    await asyncio.gather(*(create(name, text) for name, text in texts.items()))
    manifest = {
        "voice": "fi-FI-NooraNeural", "created_at": datetime.now(timezone.utc).isoformat(),
        "sample_rate": 24000, "sample_width": 2, "channels": 1, "base_volume": 10,
        "edge_tts_version": importlib.metadata.version("edge-tts"),
        "source": "Microsoft Edge online TTS via edge-tts (unofficial client)",
        "files": {name + ".wav": {"text": text, "sha256": hashlib.sha256((LIBRARY / (name + ".wav")).read_bytes()).hexdigest()}
                  for name, text in texts.items()},
    }
    temporary_manifest = LIBRARY / "manifest.json.tmp"
    temporary_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    temporary_manifest.replace(LIBRARY / "manifest.json")
    print("Nooran paikallinen kellosanasto valmis. Verkkoluontia ei tarvita painalluksella.", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
