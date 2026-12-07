"""Itsenäinen tasatuntimerkki analogiseen lähtöön, nykyisen Pi-palvelun taustalla."""

import argparse
from dataclasses import asdict, replace
from datetime import datetime
import fcntl
import json
import math
from pathlib import Path
import subprocess
import threading
import time
import wave
from zoneinfo import ZoneInfo

from pips_generator import PROFILES, PROFILE_NAMES, PipsConfig, make_pips
from speaking_clock import AlsaOutput, PlaybackCancelled


def next_boundary(now, interval_minutes=60, timezone="Europe/Helsinki"):
    zone = ZoneInfo(timezone)
    candidate = (math.floor(now / 60) + 1) * 60
    for _ in range(2880):
        local = datetime.fromtimestamp(candidate, zone)
        if (local.hour * 60 + local.minute) % interval_minutes == 0:
            return candidate
        candidate += 60
    raise ValueError("Seuraavaa pips-ajankohtaa ei löytynyt.")


def quiet_at(config, target):
    moment = datetime.fromtimestamp(target, ZoneInfo(config.timezone)).strftime("%H:%M")
    start, end = config.quiet_hours_start, config.quiet_hours_end
    if not config.quiet_hours_enabled or start == end:
        return False
    return start <= moment < end if start < end else moment >= start or moment < end


class TimeSync:
    """Tarkista järjestelmän synkronointitila erillään äänivirran kirjoittamisesta."""

    def __init__(self):
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.value, self.checked = False, float("-inf")
        self.thread = threading.Thread(target=self._run, name="pips-time-sync", daemon=True)

    def ready(self):
        with self.lock:
            return self.value and time.monotonic() - self.checked < 5

    def _run(self):
        while not self.stop.is_set():
            try:
                result = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                                        capture_output=True, text=True, timeout=2, check=True)
                value = result.stdout.strip() == "yes"
            except (OSError, subprocess.SubprocessError):
                value = False
            with self.lock:
                self.value, self.checked = value, time.monotonic()
            self.stop.wait(1)

    def close(self):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join(timeout=3)


def play_at(output, clip, target, config, synchronized=lambda: True, clock=time):
    """Viimeisen merkin alku targetissa, koko rytmi yhdessä PCM-puskurissa."""
    start = target - config.lead_seconds - config.latency_compensation_ms / 1000
    offset = clock.time() - clock.monotonic()
    deadline = clock.monotonic() + max(0, target - clock.time()) + config.tail_seconds + 2

    def guard():
        if abs(clock.time() - clock.monotonic() - offset) > 0.05:
            raise RuntimeError("Järjestelmäkello siirtyi; pips keskeytetään.")
        if config.require_time_sync and not synchronized():
            raise RuntimeError("Kello ei ole synkronoitu; pips keskeytetään.")
        if clock.monotonic() > deadline:
            raise RuntimeError("Pips-toiston määräaika ohitettiin.")

    guard()
    if start - clock.time() < 0.15:
        raise RuntimeError("Pips-aloitus myöhästyisi; koko sarja ohitetaan.")
    output.write(bytes(round(clip.rate * 0.05) * 2))
    output.start()
    while True:
        guard()
        frames = round((start - output.tail_time()) * clip.rate)
        if frames < -round(clip.rate * 0.002):
            raise RuntimeError("Pips-aloitus ohitettiin; sarjaa ei soiteta myöhässä.")
        if frames <= 0:
            break
        output.write(bytes(min(frames, max(1, clip.rate // 50)) * 2))
    estimate = output.tail_time() + config.lead_seconds + config.latency_compensation_ms / 1000
    chunk = max(1, clip.rate // 50) * 2
    for position in range(0, len(clip.data), chunk):
        guard()
        expected = start + position / (2 * clip.rate)
        if abs(output.tail_time() - expected) > 0.02:
            raise RuntimeError("Pips-äänijonon ajoitus muuttui; sarja keskeytetään.")
        output.write(clip.data[position:position + chunk])
    output.drain()
    return estimate - target


class PipsService:
    def __init__(self, path=None, sync=None, clock=time):
        self.path = Path(path) if path is not None else Path(__file__).resolve().parent / ".local/pips.json"
        self.state_path = self.path.with_name("pips-state.json")
        self.clock, self.sync = clock, sync or TimeSync()
        self.condition = threading.Condition()
        self.config = PipsConfig()
        self.listeners = []
        self.error = None
        try:
            self.config = PipsConfig(**json.loads(self.path.read_text()))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError) as error:
            self.config = replace(self.config, enabled=False)
            self.error = str(error)
        self.last_attempted = 0
        try:
            value = json.loads(self.state_path.read_text())["last_attempted"]
            if type(value) in (float, int) and math.isfinite(value) and value > 0:
                self.last_attempted = value
        except (OSError, ValueError, TypeError, KeyError):
            pass
        self.cancel = threading.Event()
        self.closed, self.playing = False, False
        self.next_target = None
        self.clips = {}
        self.owner = None
        self.thread = threading.Thread(target=self._run, name="hourly-pips", daemon=True)

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(self.config), indent=2) + "\n")
        temporary.replace(self.path)

    def snapshot(self):
        with self.condition:
            return {"enabled": self.config.enabled, "profile": self.config.profile, "playing": self.playing,
                    "next_target": self.next_target, "synchronized": self.sync.ready(), "error": self.error}

    def changed(self):
        for callback in list(self.listeners):
            try:
                callback()
            except Exception as error:
                print(f"Pips-tilapäivitys epäonnistui: {error}", flush=True)

    def toggle(self):
        self.configure(enabled=not self.snapshot()["enabled"])

    def next_profile(self):
        with self.condition:
            profile = PROFILES[(PROFILES.index(self.config.profile) + 1) % len(PROFILES)]
        self.configure(profile=profile)

    def configure(self, **changes):
        with self.condition:
            updated = replace(self.config, **changes)
            previous = self.config
            self.config = updated
            try:
                self._save()
            except OSError:
                self.config = previous
                raise
            self.cancel.set()
            self.error = None
            self.condition.notify_all()
        self.changed()
        print(f"Aikamerkki: {PROFILE_NAMES[updated.profile]}, {'ON' if updated.enabled else 'OFF'}", flush=True)

    def start(self):
        owner = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            owner = self.path.with_name("pips.lock").open("a")
            fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if not self.path.exists():
                self._save()
        except OSError as error:
            if owner is not None:
                owner.close()
            self.error = f"Pips-ajastinta ei voitu käynnistää: {error}"
            self.changed()
            return
        self.owner = owner
        self.sync.thread.start()
        self.thread.start()
        print(f"Aikamerkkiajastin valmis: {PROFILE_NAMES[self.config.profile]}, {self.config.audio_device}.", flush=True)

    def _run(self):
        previous_status = None
        while True:
            with self.condition:
                if self.closed:
                    return
                config = self.config
                ready = not config.require_time_sync or self.sync.ready()
                self.next_target = next_boundary(max(self.clock.time(), self.last_attempted),
                                                 config.interval_minutes, config.timezone) if config.enabled and ready else None
                target = self.next_target
                status = (config.enabled, ready, target, self.error)
            if status != previous_status:
                self.changed()
                previous_status = status
                if target is not None:
                    print(f"BBC PIPS: seuraava merkki {datetime.fromtimestamp(target, ZoneInfo(config.timezone)).isoformat()}", flush=True)
                elif config.enabled and not ready:
                    print("BBC PIPS odottaa kellon synkronointia.", flush=True)
            if target is not None:
                volume = config.quiet_volume_percent if quiet_at(config, target) else config.volume_percent
                key = (config, volume)
                if volume and key not in self.clips:
                    # Kellomelodian laskenta tehdään odotusaikana, ennen tarkkaa aloitusikkunaa.
                    try:
                        clip = make_pips(config, volume)
                    except Exception as error:
                        with self.condition:
                            self.error = str(error)
                            self.condition.wait(1)
                        continue
                    if len(self.clips) >= 12:
                        self.clips.pop(next(iter(self.clips)))
                    self.clips[key] = clip
                    continue
                start = target - config.lead_seconds - config.latency_compensation_ms / 1000
                remaining = start - self.clock.time()
                if remaining <= 2:
                    with self.condition:
                        if self.config != config or self.closed:
                            continue
                        self.cancel = threading.Event()
                        cancel = self.cancel
                        # Varaa ajankohta levylle ennen toistoa; myös uusi prosessi välttää saman sarjan.
                        temporary = self.state_path.with_suffix(".tmp")
                        try:
                            temporary.write_text(json.dumps({"last_attempted": target}) + "\n")
                            temporary.replace(self.state_path)
                        except OSError as error:
                            self.error = str(error)
                            self.condition.wait(1)
                            continue
                        self.last_attempted = target
                    if remaining < 0.3 or volume == 0:
                        print("BBC PIPS: sarja ohitettiin (aloitus liian lähellä tai hiljainen tunti).", flush=True)
                        continue
                    try:
                        clip = self.clips[key]
                        with self.condition:
                            self.playing, self.error = True, None
                        self.changed()
                        print(f"Aikamerkki {PROFILE_NAMES[config.profile]}: tavoite {datetime.fromtimestamp(target, ZoneInfo(config.timezone)).isoformat()}", flush=True)
                        with AlsaOutput(config.audio_device, clip.rate, self.clock, cancel) as output:
                            error = play_at(output, clip, target, config, self.sync.ready, self.clock)
                        print(f"BBC PIPS soitettu; ALSA-ajoitusarvio {error * 1000:+.2f} ms. Akustista viivettä ei ole kalibroitu.", flush=True)
                    except PlaybackCancelled:
                        print("BBC PIPS keskeytetty.", flush=True)
                    except Exception as error:
                        with self.condition:
                            self.error = str(error)
                        print(f"BBC PIPS epäonnistui: {error}", flush=True)
                    finally:
                        with self.condition:
                            self.playing = False
                        self.changed()
                    continue
            with self.condition:
                self.condition.wait(0.25)

    def close(self):
        with self.condition:
            self.closed = True
            self.cancel.set()
            self.condition.notify_all()
        if self.thread.is_alive():
            self.thread.join(timeout=3)
        self.sync.close()
        if self.owner is not None and not self.thread.is_alive():
            self.owner.close()
            self.owner = None


def main():
    parser = argparse.ArgumentParser(description="BBC pips -signaalin testi tai WAV-tiedosto.")
    parser.add_argument("--test", action="store_true", help="Soita testisarja heti; ei muuta tuntiajastinta.")
    parser.add_argument("--wav", type=Path, help="Tallenna generoitu sarja WAV-tiedostoon.")
    parser.add_argument("--volume", type=int, default=50)
    parser.add_argument("--profile", choices=PROFILES, default="bbc")
    args = parser.parse_args()
    config = PipsConfig(volume_percent=args.volume, profile=args.profile)
    clip = make_pips(config)
    if args.wav:
        args.wav.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(args.wav), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(clip.rate)
            wav.writeframes(clip.data)
    if args.test:
        print("BBC PIPS testisarja, ei oikea tasatuntimerkki.", flush=True)
        with AlsaOutput(config.audio_device, clip.rate) as output:
            output.write(bytes(round(clip.rate * 0.05) * 2))
            output.start()
            output.write(clip.data)
            output.drain()
    if not args.test and not args.wav:
        parser.error("Valitse --test tai --wav.")


if __name__ == "__main__":
    main()
