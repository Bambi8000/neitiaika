"""Yhteinen toistojono Voice HATille ja itsenäiselle Stream Deckille."""

from dataclasses import asdict, dataclass
from datetime import datetime
from functools import partial
import json
from pathlib import Path
import threading
from zoneinfo import ZoneInfo

from neitiaika import make_speech, precise_phrase, signal_phrase, time_phrase
from speaking_clock import AlsaOutput, PlaybackCancelled, announce_signal, render
from calendar_speech import date_phrase
from weather import WeatherService, weather_fragment_names, weather_phrase
from pips import PipsService

MODES = ("time", "precise", "signal", "continuous", "date", "weather")
MAX_VOLUME = 60


CITIES = (
    ("HELSINKI", "Europe/Helsinki"),
    ("LONTOO", "Europe/London"),
    ("SHANGHAI", "Asia/Shanghai"),
    ("SOUL", "Asia/Seoul"),
    ("SAN\nFRANCISCO", "America/Los_Angeles"),
)


@dataclass
class Settings:
    voice: str = "noora-local"
    timezone: str = "Europe/Helsinki"
    volume: int = 10
    selected_mode: str = "precise"


def validate(settings):
    if settings.voice not in ("noora-local", "espeak", "retro"):
        raise ValueError("Stream Deck käyttää vain paikallisia puheääniä.")
    ZoneInfo(settings.timezone)
    if type(settings.volume) is not int or not 0 <= settings.volume <= MAX_VOLUME:
        raise ValueError(f"Stream Deckin voimakkuus on välillä 0–{MAX_VOLUME}.")
    if settings.selected_mode not in MODES:
        raise ValueError("Tuntematon valittu puhetila.")
    return settings


class ClockControl:
    def __init__(self, device, defaults=None, settings_path=None, player=None):
        self.device = device
        self.defaults = validate(defaults or Settings())
        self.settings_path = Path(settings_path) if settings_path is not None else Path(__file__).resolve().parent / ".local/control-settings.json"
        self.weather = WeatherService(cache_path=self.settings_path.parent / "weather-cache.json")
        self.pips = PipsService(path=self.settings_path.parent / "pips.json")
        self.settings = self.defaults
        try:
            self.settings = validate(Settings(**json.loads(self.settings_path.read_text())))
        except FileNotFoundError:
            pass
        except (ValueError, TypeError, KeyError) as error:
            print(f"Ohjausasetukset palautetaan oletuksiin: {error}", flush=True)
        if self.settings.selected_mode in ("signal", "continuous"):
            self.settings = Settings(**{**asdict(self.settings), "selected_mode": "precise"})
        self.condition = threading.Condition()
        self.pending = None
        self.continuous = False
        self.busy = False
        self.mode = None
        self.error = None
        self.cancel = None
        self.closed = False
        self.listeners = []
        self.pips.listeners.append(self.changed)
        self.player = player or self._play
        self.worker = threading.Thread(target=self._run, name="clock-playback", daemon=True)

    def start(self):
        self.worker.start()

    def snapshot(self):
        with self.condition:
            state = {**asdict(self.settings), "busy": self.busy, "mode": self.mode,
                     "continuous": self.continuous, "error": self.error}
        return {**state, "pips": self.pips.snapshot()}

    def changed(self):
        for callback in list(self.listeners):
            try:
                callback()
            except Exception as error:
                print(f"Ohjaimen tilapäivitys epäonnistui: {error}", flush=True)

    def configure(self, **changes):
        with self.condition:
            settings = validate(Settings(**{**asdict(self.settings), **changes}))
            self.settings = settings
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.settings_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2) + "\n")
            temporary.replace(self.settings_path)
        self.changed()

    def request(self, mode):
        if mode not in MODES:
            raise ValueError("Tuntematon toistotila.")
        with self.condition:
            if self.closed:
                return
            if self.cancel is not None:
                self.cancel.set()
            self.continuous = mode == "continuous"
            self.pending = "signal" if self.continuous else mode
            self.condition.notify_all()
        self.changed()

    def select_mode(self, mode):
        if mode not in MODES:
            raise ValueError("Tuntematon puhetila.")
        self.stop()
        self.configure(selected_mode=mode)
        print(f"Puhetila valittu: {mode}. Odotan laukaisua.", flush=True)

    def trigger(self):
        with self.condition:
            mode = self.settings.selected_mode
            stop_continuous = mode == "continuous" and self.continuous
        print(f"Painikelaukaisu: {mode}", flush=True)
        if stop_continuous:
            self.stop()
        else:
            self.request(mode)

    def stop(self):
        with self.condition:
            self.continuous = False
            self.pending = None
            if self.cancel is not None:
                self.cancel.set()
            self.condition.notify_all()
        self.changed()

    def press(self, key):
        if not 0 <= key < 15:
            return
        print(f"Stream Deck: painike {key + 1}", flush=True)
        if key == 2:
            self.pips.toggle()
        elif key == 3:
            self.pips.next_profile()
        elif key in (0, 1):
            self.select_mode(MODES[key])
        elif key == 4:
            self.select_mode("weather")
        elif 5 <= key <= 9:
            self.configure(timezone=CITIES[key - 5][1])
        elif key in (10, 11):
            self.configure(voice="noora-local" if key == 10 else "retro")
        elif key in (12, 13):
            volume = max(0, min(MAX_VOLUME, self.snapshot()["volume"] + (-2 if key == 12 else 2)))
            self.configure(volume=volume)
        elif key == 14:
            self.select_mode("date")

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.closed or self.pending is not None or self.continuous)
                if self.closed:
                    return
                mode = self.pending or "signal"
                self.pending = None
                self.cancel = threading.Event()
                cancel = self.cancel
                settings = Settings(**asdict(self.settings))
                self.busy = True
                self.mode = mode
                self.error = None
            self.changed()
            try:
                self.player(mode, settings, cancel)
            except PlaybackCancelled:
                print("Toisto pysäytetty.", flush=True)
            except Exception as error:
                with self.condition:
                    self.error = str(error)
                    self.continuous = False
                print(f"Kellon toisto epäonnistui: {error}", flush=True)
            finally:
                with self.condition:
                    self.busy = False
                    self.mode = None
                    self.cancel = None
                    self.condition.notify_all()
                self.changed()

    def _play(self, mode, settings, cancel):
        speech = make_speech("retro" if settings.voice == "espeak" else settings.voice, settings.volume, self.device)
        language = getattr(speech, "language", "fi")
        zone = ZoneInfo(settings.timezone)
        if mode in ("signal", "precise"):
            precise = mode == "precise"
            announce_signal(speech, zone, settings.volume, self.device,
                            partial(precise_phrase if precise else signal_phrase, language=language), cancel=cancel,
                            interval=1 if precise else 10, lead=8.0 if precise else 10.0)
            return
        if mode == "weather":
            report = self.weather.current(settings.timezone)
            phrase = weather_phrase(report, settings.timezone, language)
            print(phrase, flush=True)
            fragments = weather_fragment_names(report, settings.timezone) if language == "fi" else None
            clip = render(speech, phrase, fragments=fragments)
        else:
            moment = datetime.now(zone)
            phrase = date_phrase(moment, language=language) if mode == "date" else time_phrase(moment, language=language)
            print(phrase, flush=True)
            clip = render(speech, phrase, date_moment=moment if mode == "date" else None)
        with AlsaOutput(self.device, clip.rate, cancel=cancel) as output:
            output.write(bytes(round(clip.rate * 0.05) * 2))
            output.start()
            output.write(clip.data)
            output.drain()

    def close(self):
        with self.condition:
            self.closed = True
            self.continuous = False
            self.pending = None
            if self.cancel is not None:
                self.cancel.set()
            self.condition.notify_all()
        if self.worker.is_alive():
            self.worker.join(timeout=5)
        self.weather.close()
        self.pips.close()
