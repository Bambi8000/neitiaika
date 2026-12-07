"""Kokoa kaikki kellonajat paikallisesta Noora-katkelmien kirjastosta."""

import array
import io
from pathlib import Path
import re
import subprocess
import sys
import wave


def fragment_texts(number_words):
    return {
        "prefix-signal": "Seuraavalla äänimerkillä kello on,",
        "prefix-precise": "Äänimerkillä kello on,",
        "prefix-now": "Kello on,",
        **{f"number-{i:02d}": word + "," for i, word in enumerate(number_words)},
        "and": "ja,",
        "seconds": "sekuntia.",
        "second": "sekunti.",
    }


def fragments_for(text, number_words):
    match = re.fullmatch(
        r"(Seuraavalla äänimerkillä kello on|Äänimerkillä kello on|Kello on) (\S+) (\S+)"
        r"(?: ja (\S+) (sekunti|sekuntia))?\.", text)
    if not match:
        raise ValueError("Teksti ei ole tuettu kellonaikailmoitus.")
    prefix, hour, minute, second, unit = match.groups()
    numbers = {word: i for i, word in enumerate(number_words)}
    if hour not in numbers or numbers[hour] > 23 or minute not in numbers:
        raise ValueError("Virheellinen kellonaika.")
    prefixes = {"Kello on": "prefix-now", "Äänimerkillä kello on": "prefix-precise",
                "Seuraavalla äänimerkillä kello on": "prefix-signal"}
    parts = [prefixes[prefix],
             f"number-{numbers[hour]:02d}", f"number-{numbers[minute]:02d}"]
    if second is not None:
        if second not in numbers or unit != ("sekunti" if numbers[second] == 1 else "sekuntia"):
            raise ValueError("Virheellinen sekuntiluku.")
        parts += ["and", f"number-{numbers[second]:02d}", "second" if numbers[second] == 1 else "seconds"]
    return parts


class LocalNooraSpeech:
    def __init__(self, fallback, volume, device, number_words, library=None):
        if not 0 <= volume <= 100:
            raise ValueError("Äänenvoimakkuuden pitää olla välillä 0–100.")
        self.fallback = fallback
        self.volume = volume
        self.device = device
        self.number_words = number_words
        self.library = Path(library) if library is not None else Path(__file__).resolve().parent / ".local/voices/noora-clock-v1"
        self.parts = {}

    def audio(self, text):
        return self.parts_audio(fragments_for(text, self.number_words))

    def date_audio(self, moment):
        from calendar_speech import date_fragment_names
        return self.parts_audio(date_fragment_names(moment))

    def parts_audio(self, names):
        audio_parts = []
        for name in names:
            if name not in self.parts:
                with wave.open(str(self.library / (name + ".wav")), "rb") as wav:
                    if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 24000):
                        raise ValueError("Noora-katkelman äänimuoto on virheellinen.")
                    data = wav.readframes(wav.getnframes())
                    if not data or len(data) % 2:
                        raise ValueError("Noora-katkelma on tyhjä tai vajaa.")
                    self.parts[name] = data
            audio_parts.append(self.parts[name])
        # Katkelmat on vaimennettu etukäteen voimakkuuteen 10. Tavallisella
        # asetuksella ei tarvita raskasta näytekohtaista Python-käsittelyä.
        pcm = bytes(round(24000 * 0.07) * 2).join(audio_parts)
        if self.volume != 10:
            samples = array.array("h", pcm)
            if sys.byteorder != "little":
                samples.byteswap()
            samples = array.array("h", (max(-32768, min(32767, round(value * self.volume / 10))) for value in samples))
            if sys.byteorder != "little":
                samples.byteswap()
            pcm = samples.tobytes()
        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(pcm)
        return audio.getvalue()

    def say(self, text):
        try:
            audio = self.audio(text)
        except (OSError, EOFError, ValueError, wave.Error) as error:
            print(f"Paikallinen Noora-tallenne puuttuu: {error}. Käytetään varaääntä.", file=sys.stderr, flush=True)
            self.fallback.say(text)
            return
        subprocess.run(["aplay", "-q", "-D", self.device], input=audio, check=True)
