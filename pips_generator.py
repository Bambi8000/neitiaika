"""BBC-tyylinen kuuden siniaaltomerkin yhtenäinen PCM-puskuri."""

import array
from dataclasses import dataclass
from datetime import time
import math
import sys
from zoneinfo import ZoneInfo

from speaking_clock import Clip

PROFILES = ("bbc", "japan", "wwv", "westminster", "neiti", "china")
PROFILE_NAMES = {"bbc": "BBC / Yle", "japan": "Japani", "wwv": "WWV",
                 "westminster": "Westminster", "neiti": "Neiti", "china": "Kiina"}


@dataclass(frozen=True)
class Event:
    onset: float
    frequency: float
    duration: float
    decay: float = 0
    bell: bool = False
    level: float = 1


PROFILE_EVENTS = {
    "japan": tuple(Event(i, 440, 0.1) for i in range(3)) + (Event(3, 880, 1.2, decay=1.5),),
    "wwv": tuple(Event(i, 1000, 0.005) for i in range(4)) + (Event(5, 1500, 0.8),),
    # Lyhyt oma Westminster-henkinen sovitus, sama kuin esittelyssä.
    "westminster": tuple(Event(i * 0.8, f, 3.0, decay=1.35, bell=True)
                         for i, f in enumerate((415.3047, 369.9944, 329.6276, 246.9417)))
                   + (Event(4.4, 164.8138, 2.5, decay=1.25, bell=True, level=1.15),),
    "neiti": (Event(0, 440, 0.12, decay=3), Event(1, 659.255, 0.5, decay=4)),
    "china": tuple(Event(i, 800, 0.25) for i in range(5)) + (Event(5, 1600, 0.5),),
}


@dataclass(frozen=True)
class PipsConfig:
    enabled: bool = True
    profile: str = "bbc"
    frequency_hz: int = 1000
    short_pip_ms: int = 100
    long_pip_ms: int = 500
    short_pip_count: int = 5
    pip_interval_ms: int = 1000
    interval_minutes: int = 60
    volume_percent: int = 50
    audio_device: str = "plughw:CARD=Headphones,DEV=0"
    sample_rate: int = 48000
    latency_compensation_ms: int = 0
    quiet_hours_enabled: bool = False
    quiet_hours_start: str = "23:00"
    quiet_hours_end: str = "07:00"
    quiet_volume_percent: int = 0
    require_time_sync: bool = True
    timezone: str = "Europe/Helsinki"

    def __post_init__(self):
        for value in (self.enabled, self.quiet_hours_enabled, self.require_time_sync):
            if type(value) is not bool:
                raise ValueError("Pips-valitsimen pitää olla totuusarvo.")
        for name, lower, upper in (("sample_rate", 8000, 96000), ("frequency_hz", 20, 20000),
                                  ("short_pip_ms", 10, 1000), ("long_pip_ms", 10, 2000),
                                  ("short_pip_count", 1, 10), ("pip_interval_ms", 100, 2000),
                                  ("interval_minutes", 1, 1440), ("volume_percent", 0, 100),
                                  ("quiet_volume_percent", 0, 100), ("latency_compensation_ms", -1000, 1000)):
            value = getattr(self, name)
            if type(value) is not int or not lower <= value <= upper:
                raise ValueError(f"Virheellinen pips-asetus: {name}.")
        if self.frequency_hz >= self.sample_rate / 2 or self.short_pip_ms >= self.pip_interval_ms:
            raise ValueError("Pips-taajuus tai merkkien väli ei sovi näytetaajuuteen.")
        if self.profile not in PROFILES or not isinstance(self.audio_device, str) or not self.audio_device:
            raise ValueError("Tuntematon pips-profiili tai tyhjä äänilaite.")
        for value in (self.quiet_hours_start, self.quiet_hours_end):
            if not isinstance(value, str) or len(value) != 5:
                raise ValueError("Hiljaiset tunnit annetaan muodossa HH:MM.")
            time.fromisoformat(value)
        ZoneInfo(self.timezone)

    @property
    def lead_seconds(self):
        return (self.short_pip_count * self.pip_interval_ms / 1000 if self.profile == "bbc"
                else PROFILE_EVENTS[self.profile][-1].onset)

    @property
    def tail_seconds(self):
        return self.long_pip_ms / 1000 if self.profile == "bbc" else PROFILE_EVENTS[self.profile][-1].duration


def _render_profile(config, volume):
    events = PROFILE_EVENTS[config.profile]
    rate = config.sample_rate
    count = round((config.lead_seconds + config.tail_seconds) * rate)
    samples = array.array("f", [0]) * count
    for event in events:
        start = round(event.onset * rate)
        length = round(event.duration * rate)
        ramp = min(round(rate * (0.002 if event.bell else 0.001)), max(1, length // 10))
        for i in range(length):
            t = i / rate
            edge = min(1, i / ramp, (length - 1 - i) / ramp)
            value = math.sin(math.tau * event.frequency * t)
            if event.bell:
                value += (0.30 * math.exp(-t) * math.sin(math.tau * event.frequency * 2 * t)
                          + 0.18 * math.exp(-t * 1.5) * math.sin(math.tau * event.frequency * 2.756 * t)
                          + 0.08 * math.exp(-t * 2) * math.sin(math.tau * event.frequency * 4.07 * t))
            samples[start + i] += event.level * edge * math.exp(-event.decay * t) * value
    peak = max(abs(value) for value in samples)
    pcm = array.array("h", (round(value / peak * volume / 100 * 32767) for value in samples))
    if sys.byteorder != "little":
        pcm.byteswap()
    return Clip(pcm.tobytes(), rate)


def make_pips(config, volume=None):
    volume = config.volume_percent if volume is None else volume
    if type(volume) is not int or not 0 <= volume <= 100:
        raise ValueError("Pips-voimakkuus on välillä 0–100.")
    if config.profile != "bbc":
        return _render_profile(config, volume)
    rate = config.sample_rate
    total = round((config.lead_seconds + config.long_pip_ms / 1000) * rate)
    samples = array.array("h", [0]) * total
    for index in range(config.short_pip_count + 1):
        duration = config.long_pip_ms if index == config.short_pip_count else config.short_pip_ms
        count = round(rate * duration / 1000)
        ramp = max(1, round(rate * 0.001))
        pulse = array.array("h", (round(32767 * volume / 100 * min(1, i / ramp, (count - 1 - i) / ramp)
                                       * math.sin(2 * math.pi * config.frequency_hz * i / rate))
                                  for i in range(count)))
        start = round(index * config.pip_interval_ms * rate / 1000)
        samples[start:start + count] = pulse
    if sys.byteorder != "little":
        samples.byteswap()
    return Clip(samples.tobytes(), rate)
