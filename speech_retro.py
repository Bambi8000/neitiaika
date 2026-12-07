"""Paikalliset, tasaisella äänenkorkeudella puhuvat robottiäänet."""

import array
import io
import json
from pathlib import Path
import subprocess
import sys
import wave

from neitiaika import EspeakSpeech, VOICE_HAT_DEVICE
from speaking_clock import read_clip


PRESETS = {
    "robot-fi": {"name": "Suomirobotti", "language": "fi", "voice": "fi+robosoft3", "speed": 140, "pitch": 35, "digital": False},
    "robot-en": {"name": "English robot", "language": "en", "voice": "en-us+robosoft3", "speed": 140, "pitch": 25, "digital": False},
    "computer-en": {"name": "8-bit computer", "language": "en", "voice": "en-us+klatt", "speed": 145, "pitch": 35, "digital": True},
}
SETTINGS = Path(__file__).resolve().parent / ".local/retro-settings.json"


def selected_preset():
    try:
        preset = json.loads(SETTINGS.read_text())["preset"]
        return preset if preset in PRESETS else "robot-fi"
    except (OSError, ValueError, KeyError, TypeError):
        return "robot-fi"


class RetroSpeech(EspeakSpeech):
    def __init__(self, volume=10, device=VOICE_HAT_DEVICE, preset=None):
        super().__init__(volume, device)
        self.preset = preset or selected_preset()
        self.profile = PRESETS[self.preset]
        self.language = self.profile["language"]

    def audio(self, text):
        profile = self.profile
        audio = subprocess.run(
            ["espeak-ng", "-v", profile["voice"], "-s", str(profile["speed"]),
             "-p", str(profile["pitch"]), "-P", "0", "-a", str(100 if profile["digital"] else self.volume),
             "--stdout", text], stdout=subprocess.PIPE, check=True,
        ).stdout
        if not profile["digital"]:
            return audio
        clip = read_clip(audio)
        samples = array.array("h", clip.data)
        if sys.byteorder != "little":
            samples.byteswap()
        stride = max(1, round(clip.rate / 8000))
        held = 0
        output = array.array("h")
        for i, sample in enumerate(samples):
            if i % stride == 0:
                held = max(-32768, min(32767, round(sample / 256) * 256))
            output.append(round(held * self.volume / 100))
        if sys.byteorder != "little":
            output.byteswap()
        wav_bytes = io.BytesIO()
        with wave.open(wav_bytes, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(clip.rate)
            wav.writeframes(output.tobytes())
        return wav_bytes.getvalue()
