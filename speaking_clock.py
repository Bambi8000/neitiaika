"""Tulevan ajan puhe ja aikamerkki samassa ALSA-toistovirrassa.

Ajoitus käyttää järjestelmäkelloa ja ALSA:n raportoimaa toistojonon viivettä.
Kaiuttimen fyysistä viivettä ei ole kalibroitu.
"""

import array
import ctypes
from ctypes.util import find_library
from dataclasses import dataclass
from datetime import datetime
import io
import math
import subprocess
import sys
import time
import wave


class PlaybackCancelled(Exception):
    """Käyttäjän Stop tai uusi toistopyyntö."""


@dataclass
class Clip:
    data: bytes
    rate: int

    @property
    def duration(self):
        return len(self.data) / (2 * self.rate)


def read_clip(audio):
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getframerate() <= 0:
                raise RuntimeError("Aikamerkkitila tarvitsee 16-bit mono-WAV-puheen.")
            # eSpeakin stdout-WAV:ssa kehyksiä on otsakkeessa enemmän kuin
            # tiedostossa. Todellinen pituus lasketaan luetuista tavuista.
            clip = Clip(wav.readframes(wav.getnframes()), wav.getframerate())
    except (wave.Error, EOFError) as error:
        raise RuntimeError("Puhetallenne ei ole kelvollinen WAV.") from error
    if not clip.data or len(clip.data) % 2:
        raise RuntimeError("Puhetallenteen pituus on virheellinen.")
    return clip


def next_target(now, lead=10.0, interval=10):
    return math.ceil((now + lead) / interval) * interval


def tone(rate, volume):
    count = round(rate * 0.1)
    ramp = max(1, round(rate * 0.002))
    samples = array.array("h", (
        round(32767 * volume / 100 * min(1, i / ramp, (count - 1 - i) / ramp)
              * math.sin(2 * math.pi * 1000 * i / rate))
        for i in range(count)
    ))
    if sys.byteorder != "little":
        samples.byteswap()
    return samples.tobytes()


class AlsaOutput:
    """Pieni libasound-sovitin. XRUN keskeyttää aikamerkin; sitä ei toisteta myöhässä."""

    def __init__(self, device, rate, clock=time, cancel=None):
        self.rate = rate
        self.clock = clock
        self.cancel = cancel
        self.check_cancel()
        library = find_library("asound")
        if not library:
            raise RuntimeError("ALSA-kirjastoa ei löydy. Aikamerkin laitetesti tarvitsee Raspberry Pi:n.")
        self.lib = ctypes.CDLL(library)
        pointer = ctypes.c_void_p
        self.lib.snd_pcm_open.argtypes = [ctypes.POINTER(pointer), ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        self.lib.snd_pcm_set_params.argtypes = [pointer, ctypes.c_int, ctypes.c_int, ctypes.c_uint,
                                                ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
        self.lib.snd_pcm_writei.argtypes = [pointer, pointer, ctypes.c_ulong]
        self.lib.snd_pcm_writei.restype = ctypes.c_long
        self.lib.snd_pcm_delay.argtypes = [pointer, ctypes.POINTER(ctypes.c_long)]
        for name in ("snd_pcm_start", "snd_pcm_state", "snd_pcm_drop", "snd_pcm_drain", "snd_pcm_close"):
            getattr(self.lib, name).argtypes = [pointer]
        self.lib.snd_strerror.argtypes = [ctypes.c_int]
        self.lib.snd_strerror.restype = ctypes.c_char_p
        self.handle = pointer()
        # Avaa ensin nonblocking-tilassa, jotta varattu äänikortti ei odotuta
        # aikamerkkiä. Itse kirjoitukset vaihdetaan estävään tilaan.
        self.check(self.lib.snd_pcm_open(ctypes.byref(self.handle), device.encode(), 0, 1))
        try:
            self.lib.snd_pcm_nonblock.argtypes = [pointer, ctypes.c_int]
            self.check(self.lib.snd_pcm_nonblock(self.handle, 0))
            # S16_LE=2, RW_INTERLEAVED=3, mono, muunnokset sallittu, 100 ms puskuri.
            self.check(self.lib.snd_pcm_set_params(self.handle, 2, 3, 1, rate, 1, 100000))
        except BaseException:
            self.lib.snd_pcm_close(self.handle)
            raise

    def check(self, result):
        if result < 0:
            raise RuntimeError("ALSA: " + self.lib.snd_strerror(result).decode())
        return result

    def check_cancel(self):
        if self.cancel is not None and self.cancel.is_set():
            raise PlaybackCancelled()

    def write(self, data):
        buffer = ctypes.create_string_buffer(data)
        offset = 0
        chunk = max(1, self.rate // 50)
        while offset < len(data):
            self.check_cancel()
            frames = min(chunk, (len(data) - offset) // 2)
            written = self.check(self.lib.snd_pcm_writei(
                self.handle, ctypes.c_void_p(ctypes.addressof(buffer) + offset), frames))
            if written == 0:
                raise RuntimeError("ALSA ei vastaanottanut äänidataa.")
            offset += written * 2

    def start(self):
        if self.lib.snd_pcm_state(self.handle) == 2:  # PREPARED
            self.check(self.lib.snd_pcm_start(self.handle))

    def tail_time(self):
        delay = ctypes.c_long()
        before = self.clock.time()
        self.check(self.lib.snd_pcm_delay(self.handle, ctypes.byref(delay)))
        after = self.clock.time()
        if delay.value < 0:
            raise RuntimeError("ALSA:n toistopuskuri alittui; aikamerkki perutaan.")
        return (before + after) / 2 + delay.value / self.rate

    def drain(self):
        self.check(self.lib.snd_pcm_drain(self.handle))

    def __enter__(self):
        return self

    def __exit__(self, error_type, error, traceback):
        if error_type is not None:
            self.lib.snd_pcm_drop(self.handle)
        self.lib.snd_pcm_close(self.handle)


def play_signal(output, clip, target, volume, clock=time, requested_at=None):
    """Täytä puheen jälkeinen tauko toistojonon kellosta laskien ja lisää merkki."""
    if target - clock.time() < clip.duration + 0.2:
        raise RuntimeError("Puhe ei ehtisi ennen ilmoitettua aikamerkkiä.")
    clock_offset = clock.time() - clock.monotonic()
    deadline = clock.monotonic() + target - clock.time() + 2
    output.write(bytes(round(clip.rate * 0.05) * 2))
    output.start()
    if requested_at is not None:
        latency = clock.monotonic() - requested_at + output.tail_time() - clock.time()
        print(f"Puheen alun ohjelmallinen viivearvio pyynnöstä: {latency * 1000:.1f} ms.", flush=True)
    output.write(clip.data)
    while True:
        if abs(clock.time() - clock.monotonic() - clock_offset) > 0.05:
            raise RuntimeError("Järjestelmäkello siirtyi kesken ilmoituksen; aikamerkki perutaan.")
        if clock.monotonic() > deadline:
            raise RuntimeError("Aikamerkin odotus ylitti määräajan.")
        frames = round((target - output.tail_time()) * clip.rate)
        if frames < -round(clip.rate * 0.002):
            raise RuntimeError("Aikamerkin määräaika ohitettiin; myöhästynyttä merkkiä ei soiteta.")
        if frames <= 0:
            break
        output.write(bytes(min(frames, max(1, clip.rate // 50)) * 2))
    estimate = output.tail_time()
    output.write(tone(clip.rate, volume))
    output.drain()
    return estimate - target


def render(speech, text, date_moment=None, fragments=None):
    try:
        if fragments is not None and callable(getattr(speech, "parts_audio", None)):
            return read_clip(speech.parts_audio(fragments))
        if date_moment is not None and callable(getattr(speech, "date_audio", None)):
            return read_clip(speech.date_audio(date_moment))
        return read_clip(speech.audio(text))
    except (OSError, EOFError, ValueError, wave.Error, subprocess.SubprocessError, RuntimeError) as error:
        fallback = getattr(speech, "fallback", None)
        if fallback is None:
            raise
        print(f"Nooran puhetta ei saatu: {error}. Käytetään varaääntä.", file=sys.stderr, flush=True)
        return read_clip(fallback.audio(text))


def announce_signal(speech, timezone, volume, device, phrase_builder, dry_run=False, clock=time, cancel=None,
                    interval=10, lead=10.0):
    requested_at = clock.monotonic()
    for attempt in range(3):
        started = clock.time()
        target = next_target(started, lead, interval)
        moment = datetime.fromtimestamp(target, timezone)
        phrase = phrase_builder(moment)
        if dry_run:
            print(phrase, flush=True)
            print(f"Aikamerkin tavoite: {moment.isoformat()}", flush=True)
            return
        clip = render(speech, phrase)
        prepared = clock.time()
        if target - prepared >= clip.duration + 0.5:
            print(phrase, flush=True)
            print(f"Aikamerkin tavoite: {moment.isoformat()}", flush=True)
            with AlsaOutput(device, clip.rate, clock, cancel=cancel) as output:
                error = play_signal(output, clip, target, volume, clock, requested_at=requested_at)
            print(f"Aikamerkki soitettu; ALSA-jonon ajoitusarvio {error * 1000:+.2f} ms tavoitteesta."
                  " Fyysistä ulostuloviivettä ei ole kalibroitu.", flush=True)
            return
        lead = max(lead + interval, prepared - started + clip.duration + 2)
        print("Puheen valmistelu vei aikaa. Valitaan myöhempi aikamerkki.", flush=True)
    raise RuntimeError("Puhetta ei saatu valmisteltua ajoissa; aikamerkkiä ei soitettu.")
