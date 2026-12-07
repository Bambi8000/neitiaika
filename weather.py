"""Open-Meteon mallipohjainen sää taustalta; PTT käyttää vain tuoretta välimuistia."""

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from calendar_speech import integer_words

# Kaupunkien keskustat, samassa järjestyksessä kuin Stream Deckissä.
LOCATIONS = {
    "Europe/Helsinki": (60.1699, 24.9384, "Helsingissä", "Helsinki"),
    "Europe/London": (51.5074, -0.1278, "Lontoossa", "London"),
    "Asia/Shanghai": (31.2304, 121.4737, "Shanghaissa", "Shanghai"),
    "Asia/Seoul": (37.5665, 126.9780, "Soulissa", "Seoul"),
    "America/Los_Angeles": (37.7749, -122.4194, "San Franciscossa", "San Francisco"),
}
MAX_AGE = 30 * 60
CONDITIONS = {
    0: ("selkeää", "clear"), 1: ("enimmäkseen selkeää", "mainly clear"),
    2: ("puolipilvistä", "partly cloudy"), 3: ("pilvistä", "overcast"),
    45: ("sumua", "foggy"), 48: ("huurtavaa sumua", "freezing fog"),
    51: ("heikkoa tihkusadetta", "light drizzle"),
    53: ("kohtalaista tihkusadetta", "moderate drizzle"),
    55: ("voimakasta tihkusadetta", "heavy drizzle"),
    56: ("heikkoa jäätävää tihkusadetta", "light freezing drizzle"),
    57: ("voimakasta jäätävää tihkusadetta", "heavy freezing drizzle"),
    61: ("heikkoa vesisadetta", "light rain"),
    63: ("kohtalaista vesisadetta", "moderate rain"),
    65: ("voimakasta vesisadetta", "heavy rain"),
    66: ("heikkoa jäätävää sadetta", "light freezing rain"),
    67: ("voimakasta jäätävää sadetta", "heavy freezing rain"),
    71: ("heikkoa lumisadetta", "light snow"),
    73: ("kohtalaista lumisadetta", "moderate snow"),
    75: ("voimakasta lumisadetta", "heavy snow"),
    77: ("lumijyväsiä", "snow grains"),
    80: ("heikkoja sadekuuroja", "light rain showers"),
    81: ("kohtalaisia sadekuuroja", "moderate rain showers"),
    82: ("voimakkaita sadekuuroja", "heavy rain showers"),
    85: ("heikkoja lumikuuroja", "light snow showers"),
    86: ("voimakkaita lumikuuroja", "heavy snow showers"),
    95: ("ukkosta", "thunderstorms"),
    96: ("ukkosta ja heikkoja rakeita", "thunderstorms with light hail"),
    99: ("ukkosta ja voimakkaita rakeita", "thunderstorms with heavy hail"),
}
UNAVAILABLE = ("Säätietoja ei juuri nyt ole saatavilla.", "Weather information is currently unavailable.")


@dataclass(frozen=True)
class WeatherReport:
    valid_at: float
    temperature: float
    wind: float
    code: int

    def __post_init__(self):
        for value, lower, upper in ((self.valid_at, 0, 100000000000),
                                    (self.temperature, -99, 70), (self.wind, 0, 99)):
            if type(value) not in (int, float) or not math.isfinite(value) or not lower <= value <= upper:
                raise ValueError("Virheellinen säälukema.")
        if type(self.code) is not int or not 0 <= self.code <= 99:
            raise ValueError("Virheellinen säätilakoodi.")


def rounded(value):
    return int(math.copysign(math.floor(abs(value) + 0.5), value))


def weather_fragment_texts():
    return {
        **{f"weather-city-{i}": f"Sää {location[2]},"
           for i, location in enumerate(LOCATIONS.values())},
        **{f"weather-code-{code}": words[0] + "." for code, words in CONDITIONS.items()},
        "weather-code-unknown": "säätilan kuvaus ei saatavilla.",
        "weather-temperature": "Lämpötila,", "weather-minus": "miinus,",
        "weather-degree": "aste,", "weather-degrees": "astetta,",
        "weather-wind": "tuuli,", "weather-wind-one": "metri sekunnissa.",
        "weather-wind-many": "metriä sekunnissa.", "weather-unavailable": UNAVAILABLE[0],
    }


def weather_fragment_names(report, zone):
    if report is None or zone not in LOCATIONS:
        return ["weather-unavailable"]
    temperature, wind = rounded(report.temperature), rounded(report.wind)
    names = [f"weather-city-{list(LOCATIONS).index(zone)}",
             f"weather-code-{report.code}" if report.code in CONDITIONS else "weather-code-unknown",
             "weather-temperature"]
    if temperature < 0:
        names.append("weather-minus")
    names += [f"number-{abs(temperature):02d}", "weather-degree" if abs(temperature) == 1 else "weather-degrees",
              "weather-wind", f"number-{wind:02d}", "weather-wind-one" if wind == 1 else "weather-wind-many"]
    return names


def weather_phrase(report, zone, language="fi"):
    if report is None or zone not in LOCATIONS:
        return UNAVAILABLE[language == "en"]
    temperature, wind = rounded(report.temperature), rounded(report.wind)
    if language == "en":
        condition = CONDITIONS.get(report.code, ("", "weather description unavailable"))[1]
        temp = ("minus " if temperature < 0 else "") + integer_words(abs(temperature), "en")
        return (f"The weather service reports {condition} in {LOCATIONS[zone][3]}. "
                f"Temperature {temp} {'degree' if abs(temperature) == 1 else 'degrees'} Celsius. "
                f"Wind {integer_words(wind, 'en')} {'metre' if wind == 1 else 'metres'} per second.")
    condition = CONDITIONS.get(report.code, ("säätilan kuvaus ei saatavilla", ""))[0]
    temp = ("miinus " if temperature < 0 else "") + integer_words(abs(temperature))
    return (f"Sää {LOCATIONS[zone][2]}, {condition}. "
            f"Lämpötila {temp} {'aste' if abs(temperature) == 1 else 'astetta'}, "
            f"tuuli {integer_words(wind)} {'metri' if wind == 1 else 'metriä'} sekunnissa.")


class WeatherService:
    """Yksi taustasäie päivittää kaikki viisi kaupunkia 10 minuutin välein."""

    def __init__(self, cache_path=None, clock=time.time, opener=urlopen):
        self.path = Path(cache_path) if cache_path is not None else Path(__file__).resolve().parent / ".local/weather-cache.json"
        self.clock, self.opener = clock, opener
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, name="weather-fetch", daemon=True)
        self.reports = {}
        try:
            saved = json.loads(self.path.read_text())
            if saved.get("source") == "Open-Meteo" and saved.get("version") == 1:
                self.reports = {zone: WeatherReport(**report) for zone, report in saved["reports"].items() if zone in LOCATIONS}
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass

    def current(self, zone):
        with self.lock:
            report = self.reports.get(zone)
        if report is None or not -300 <= self.clock() - report.valid_at <= MAX_AGE:
            return None
        return report

    def refresh(self):
        query = urlencode({
            "latitude": ",".join(str(item[0]) for item in LOCATIONS.values()),
            "longitude": ",".join(str(item[1]) for item in LOCATIONS.values()),
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "temperature_unit": "celsius", "wind_speed_unit": "ms", "timeformat": "unixtime",
        })
        request = Request("https://api.open-meteo.com/v1/forecast?" + query,
                          headers={"User-Agent": "NeitiAika/0.1 (personal speaking clock)", "Accept": "application/json"})
        with self.opener(request, timeout=5) as response:
            raw = response.read(128 * 1024 + 1)
        if len(raw) > 128 * 1024:
            raise ValueError("Sääpalvelun vastaus on liian suuri.")
        payload = json.loads(raw)
        if not isinstance(payload, list) or len(payload) != len(LOCATIONS):
            raise ValueError("Sääpalvelun kaupunkilista on virheellinen.")
        reports = {}
        for zone, item in zip(LOCATIONS, payload):
            units, current = item["current_units"], item["current"]
            if units["temperature_2m"] != "°C" or units["wind_speed_10m"] != "m/s" or units["time"] != "unixtime":
                raise ValueError("Sääpalvelun mittayksikkö on virheellinen.")
            report = WeatherReport(current["time"], current["temperature_2m"], current["wind_speed_10m"], current["weather_code"])
            if not -300 <= self.clock() - report.valid_at <= MAX_AGE:
                raise ValueError("Sääpalvelu ei palauttanut riittävän tuoretta tietoa.")
            reports[zone] = report
        with self.lock:
            self.reports = reports
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"version": 1, "source": "Open-Meteo",
                                         "reports": {zone: asdict(report) for zone, report in reports.items()}}) + "\n")
        temporary.replace(self.path)

    def start(self):
        self.thread.start()

    def _run(self):
        while not self.stop_event.is_set():
            delay = 600
            try:
                self.refresh()
                print("Säätiedot päivitetty: Open-Meteo, viisi kaupunkia.", flush=True)
            except Exception as error:
                delay = 60
                print(f"Säätietojen päivitys ei onnistunut: {error}", flush=True)
            self.stop_event.wait(delay)

    def close(self):
        self.stop_event.set()
        if self.thread.is_alive():
            self.thread.join(timeout=1)
