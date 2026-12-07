"""Valmistele kolme hiljaista retroääninäytettä paikallisesti Pi:llä."""

from datetime import datetime
import json
from pathlib import Path
import sys
import time
import wave

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from neitiaika import time_phrase
from speech_retro import PRESETS, RetroSpeech
from speaking_clock import read_clip

output = PROJECT / ".local/retro-samples"
output.mkdir(parents=True, exist_ok=True)
manifest = []
for index, (preset, profile) in enumerate(PRESETS.items(), 1):
    speech = RetroSpeech(volume=10, preset=preset)
    text = time_phrase(datetime(2026, 12, 6, 22, 30, 40), True, speech.language)
    started = time.monotonic()
    clip = read_clip(speech.audio(text))
    target = output / f"{index}-{preset}.wav"
    with wave.open(str(target), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(clip.rate)
        wav.writeframes(clip.data)
    manifest.append({"preset": preset, "name": profile["name"], "text": text,
                     "file": target.name, "seconds": clip.duration,
                     "generation_seconds": time.monotonic() - started})
    print(f"{index}. {profile['name']}: {clip.duration:.1f} sekuntia", flush=True)
(output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
