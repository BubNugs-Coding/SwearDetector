import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
BEEP_PATH = ASSETS_DIR / "beep.wav"


def ensure_beep_file() -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if BEEP_PATH.exists():
        return BEEP_PATH

    sample_rate = 44100
    duration = 0.45
    frequency = 880.0
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    wave = 0.9 * np.sin(2 * np.pi * frequency * t)
    fade = int(sample_rate * 0.02)
    wave[:fade] *= np.linspace(0, 1, fade)
    wave[-fade:] *= np.linspace(1, 0, fade)
    sf.write(BEEP_PATH, wave.astype(np.float32), sample_rate)
    return BEEP_PATH


def play_beep(volume: int = 10) -> None:
    path = ensure_beep_file()
    volume = max(0, min(255, volume))
    subprocess.run(
        ["afplay", "-v", str(volume), str(path)],
        check=False,
    )
