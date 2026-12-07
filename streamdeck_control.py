"""Stream Deckin kuvat, USB-yhteys ja Voice HATin rinnakkainen ohjaus Pi:llä."""

from pathlib import Path
import signal
import threading

from PIL import Image, ImageDraw, ImageFont
from StreamDeck.DeviceManager import DeviceManager
from StreamDeck.ImageHelpers import PILHelper

from clock_control import CITIES, MAX_VOLUME, ClockControl, Settings


def key_style(index, state):
    active = False
    accent = "#4EACD4"
    if index < 5:
        labels = ("AIKA", "SEKUNNIT", "ON", "MERKKI", "SÄÄ")
        label = labels[index]
        accent = "#ECAD59"
        active = state.get("selected_mode", "signal") == ("time", "precise", "signal", "continuous", "weather")[index]
        if index == 2:
            pips = state.get("pips", {})
            active = pips.get("enabled", True)
            label = "ON" if active else "OFF"
            accent = "#F27370" if pips.get("error") else "#A5BD87"
        if index == 3:
            profile = state.get("pips", {}).get("profile", "bbc")
            label = "MERKKI\n" + {"bbc": "BBC/Yle", "japan": "JAPANI", "wwv": "WWV",
                                     "westminster": "WEST-\nMINSTER", "neiti": "NEITI", "china": "KIINA"}[profile]
            active = True
    elif index < 10:
        label, zone = CITIES[index - 5]
        active = zone == state["timezone"]
    else:
        label = ("Neiti", "RETRO", f"ÄÄNI -\n{state['volume']}", f"ÄÄNI +\n{state['volume']}", "PÄIVÄ-\nMÄÄRÄ")[index - 10]
        accent = "#A5BD87"
        active = (index == 10 and state["voice"] == "noora-local") or (index == 11 and state["voice"] in ("espeak", "retro"))
        if index == 14:
            accent = "#ECAD59"
            active = state.get("selected_mode") == "date"
    return label, accent, active


def key_image(index, state, size=(72, 72)):
    label, accent, active = key_style(index, state)
    width, height = size
    image = Image.new("RGB", size, accent if active else "#111D2A")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((1, 1, width - 2, height - 2), radius=7,
                           outline=accent, width=3 if active else 1)
    foreground = "#111821" if active else "#F5F5F0"
    lines = label.split("\n")
    font = None
    for font_size in range(14, 7, -1):
        font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
        font = ImageFont.truetype(str(font_path), font_size) if font_path.is_file() else ImageFont.load_default(size=font_size)
        if max(draw.textlength(line, font=font) for line in lines) <= width - 10:
            break
    draw.multiline_text((width / 2, height / 2), label, font=font, fill=foreground,
                        anchor="mm", align="center", spacing=5)
    return image


def save_preview(state, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (5 * 80 + 8, 3 * 80 + 8), "#05090E")
    for key in range(15):
        image.paste(key_image(key, state), (8 + (key % 5) * 80, 8 + (key // 5) * 80))
    image.save(path)


class StreamDeckSurface:
    def __init__(self, control):
        self.control = control
        self.stop_event = threading.Event()
        self.dirty = threading.Event()
        self.deck = None
        self.last = {}
        self.thread = threading.Thread(target=self._run, name="streamdeck-usb", daemon=True)
        self.control.listeners.append(self.dirty.set)

    def start(self):
        self.thread.start()

    def _key(self, deck, key, state):
        if state and 0 <= key < 15:
            try:
                self.control.press(key)
            except Exception as error:
                print(f"Stream Deck -painikkeen toiminto epäonnistui: {error}", flush=True)

    def _refresh(self):
        state = self.control.snapshot()
        for key in range(15):
            style = key_style(key, state)
            if self.last.get(key) == style:
                continue
            image = key_image(key, state, self.deck.key_image_format()["size"])
            native = PILHelper.to_native_key_format(self.deck, image)
            with self.deck:
                self.deck.set_key_image(key, native)
            self.last[key] = style

    def _disconnect(self):
        if self.deck is not None:
            try:
                self.deck.close()
            except Exception:
                pass
        self.deck = None
        self.last.clear()

    def _run(self):
        last_error = None
        while not self.stop_event.is_set():
            try:
                if self.deck is None:
                    devices = [deck for deck in DeviceManager().enumerate() if deck.is_visual() and deck.key_count() == 15]
                    if not devices:
                        self.stop_event.wait(2)
                        continue
                    self.deck = devices[0]
                    self.deck.open()
                    self.deck.reset()
                    self.deck.set_brightness(35)
                    self.deck.set_key_callback(self._key)
                    self.last.clear()
                    self._refresh()
                    save_preview(self.control.snapshot(), Path(__file__).resolve().parent / ".local/streamdeck-preview.png")
                    print(f"Stream Deck valmis: {self.deck.deck_type()}, 15 painiketta.", flush=True)
                    last_error = None
                self.dirty.wait(0.5)
                self.dirty.clear()
                if not self.deck.connected():
                    raise OSError("USB-laite irrotettu")
                self._refresh()
            except Exception as error:
                if str(error) != last_error:
                    print(f"Stream Deck odottaa yhteyttä: {error}", flush=True)
                    last_error = str(error)
                self._disconnect()
                self.stop_event.wait(2)
        self._disconnect()

    def close(self):
        self.stop_event.set()
        self.dirty.set()
        if self.thread.is_alive():
            self.thread.join(timeout=3)


def run_controls(args):
    default_mode = "precise" if args.signal or args.seconds else "time"
    control = ClockControl(args.device, defaults=Settings(args.voice, args.timezone, min(args.volume, MAX_VOLUME), default_mode))
    surface = StreamDeckSurface(control)
    stop = threading.Event()
    previous = signal.signal(signal.SIGTERM, lambda *_: stop.set())
    factory = None
    button = None
    try:
        control.start()
        control.weather.start()
        control.pips.start()
        surface.start()
        if args.button:
            from gpiozero import Button
            from gpiozero.pins.lgpio import LGPIOFactory
            factory = LGPIOFactory()
            button = Button(23, pull_up=True, bounce_time=0.1, pin_factory=factory)
            button.when_pressed = control.trigger
        print("Itsenäinen Neiti Aika valmis: Stream Deck ja Voice HAT.", flush=True)
        while not stop.wait(0.5):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        if button is not None:
            button.close()
        if factory is not None:
            factory.close()
        control.close()
        surface.close()
        signal.signal(signal.SIGTERM, previous)
