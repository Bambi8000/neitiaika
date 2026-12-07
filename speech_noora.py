"""Noora-puhe tallennetaan paikallisesti, jotta sama teksti toimii myös ilman verkkoa."""

import array
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import wave


class NooraSpeech:
    def __init__(self, fallback, volume, device, cache_dir=None, python=None):
        if not 0 <= volume <= 100:
            raise ValueError("Äänenvoimakkuuden pitää olla välillä 0–100.")
        self.fallback = fallback
        self.volume = volume
        self.device = device
        self.project_dir = Path(__file__).resolve().parent
        self.cache_dir = Path(cache_dir) if cache_dir is not None else self.project_dir / ".local/audio-cache/noora-v1"
        self.python = Path(python) if python is not None else self.project_dir / ".venv-voices/bin/python"

    def cache_path(self, text):
        return self.cache_dir / (hashlib.sha256(text.encode("utf-8")).hexdigest() + ".wav")

    def audio(self, text):
        target = self.cache_path(text)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        if not target.is_file():
            subprocess.run(
                [str(self.python), str(self.project_dir / "scripts/synthesize-noora.py"),
                 "--text", text, "--output", str(target)],
                check=True, timeout=15,
            )
        with wave.open(str(target), "rb") as wav:
            if wav.getsampwidth() != 2 or wav.getnchannels() != 1 or wav.getnframes() == 0:
                raise ValueError("Nooran tallenne ei ole kelvollinen 16-bit mono-WAV.")
            params = wav.getparams()
            samples = array.array("h", wav.readframes(wav.getnframes()))
        if sys.byteorder != "little":
            samples.byteswap()
        quiet = array.array("h", (round(value * self.volume / 100) for value in samples))
        if sys.byteorder != "little":
            quiet.byteswap()
        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setparams(params)
            wav.writeframes(quiet.tobytes())
        return audio.getvalue()

    def say(self, text):
        try:
            audio = self.audio(text)
        except (OSError, EOFError, ValueError, wave.Error, subprocess.SubprocessError) as error:
            print(f"Nooran tallennetta ei saatu: {error}. Käytetään eSpeak-varaääntä.", file=sys.stderr, flush=True)
            self.fallback.say(text)
            return
        # Toistolaitteen virhe raportoidaan kutsujalle. Se ei aiheuta uutta verkkoluontia.
        subprocess.run(["aplay", "-q", "-D", self.device], input=audio, check=True)
