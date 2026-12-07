"""Tee suomenkielisten naisäänien kuuntelunäytteet erillään kellopalvelusta.

Verkkoyhteyttä tarvitaan näytteiden luomiseen, ei niiden toistamiseen.
Riippuvuudet erilliseen ympäristöön: edge-tts, miniaudio.
"""

import argparse
import array
import asyncio
from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
import sys
import wave

import edge_tts
import miniaudio


TEXT = (
    "Neiti Aika. Kello on kaksikymmentäkaksi kolmekymmentä. "
    "Seuraavalla äänimerkillä kello on kaksikymmentäkaksi, "
    "kolmekymmentä ja nolla sekuntia."
)


async def generate(output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    all_voices = await asyncio.wait_for(edge_tts.list_voices(), timeout=45)
    voices = {voice["ShortName"]: voice for voice in all_voices if voice["Locale"] == "fi-FI"}
    print("Saatavilla olevat suomenkieliset äänet:", list(voices), flush=True)
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "text": TEXT,
        "source": "Microsoft Edge online TTS via edge-tts (unofficial client)",
        "edge_tts_version": importlib.metadata.version("edge-tts"),
        "miniaudio_version": importlib.metadata.version("miniaudio"),
        "playback_gain": 0.1,
        "samples": [],
    }
    for label, voice_name in (("selma", "fi-FI-SelmaNeural"), ("noora", "fi-FI-NooraNeural")):
        if voice_name not in voices:
            print(f"Ääntä ei ole tällä palvelulla saatavilla: {voice_name}", flush=True)
            continue
        if voices[voice_name]["Gender"] != "Female":
            raise RuntimeError(f"Ääni ei ole palvelun mukaan naisääni: {voice_name}")
        mp3 = output_dir / f"{label}.mp3"
        await asyncio.wait_for(edge_tts.Communicate(TEXT, voice_name).save(str(mp3)), timeout=60)
        decoded = miniaudio.decode_file(str(mp3), output_format=miniaudio.SampleFormat.SIGNED16,
                                        nchannels=1, sample_rate=24000)
        if not decoded.samples or not any(decoded.samples):
            raise RuntimeError(f"Tyhjä ääninäyte: {voice_name}")
        samples = array.array("h", (round(value * 0.1) for value in decoded.samples))
        if sys.byteorder != "little":
            samples.byteswap()
        wav_path = output_dir / f"{label}-quiet.wav"
        with wave.open(str(wav_path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(samples.tobytes())
        manifest["samples"].append({"voice": voice_name, "file": wav_path.name,
                                     "seconds": len(samples) / 24000})
        (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        print(f"Valmis: {wav_path.name}, {len(samples) / 24000:.1f} sekuntia", flush=True)
    if not manifest["samples"]:
        raise RuntimeError("Yhtään pyydetyistä naisäänistä ei ollut saatavilla.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parents[1] / ".local" / "voice-tests")
    args = parser.parse_args()
    asyncio.run(generate(args.output_dir))
