from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from swear_detector.wordlist import Blocklist, load_blocklist

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"
DEFAULT_CUSTOM_BLACKLIST = "data/custom_blacklist.txt"


DEFAULT_STATS_FILE = "data/stats.json"


@dataclass
class Settings:
    config_path: Path
    custom_blacklist_path: Path
    stats_path: Path
    stats_chart_days: int
    blocklist: Blocklist
    cooldown_seconds: float
    model_size: str
    compute_type: str
    sample_rate: int
    min_speech_seconds: float
    max_chunk_seconds: float
    energy_threshold: float
    silence_duration_seconds: float
    beep_volume: int


def _read_config_data(config_path: Path) -> dict:
    with config_path.open(encoding="utf-8") as f:
        return json.load(f)


def reload_blocklist(settings: Settings) -> Blocklist:
    data = _read_config_data(settings.config_path)
    config_dir = settings.config_path.parent

    extra = [str(w) for w in data.get("extra_words", [])]
    if "words" in data:
        extra.extend(str(w) for w in data["words"])

    settings.blocklist = load_blocklist(
        config_dir=config_dir,
        wordlist_file=data.get("wordlist_file"),
        custom_blacklist_file=data.get("custom_blacklist_file", DEFAULT_CUSTOM_BLACKLIST),
        extra_words=extra,
    )
    return settings.blocklist


def load_settings(path: Optional[Path] = None) -> Settings:
    config_path = path or DEFAULT_CONFIG_PATH
    data = _read_config_data(config_path)
    config_dir = config_path.parent

    extra = [str(w) for w in data.get("extra_words", [])]
    if "words" in data:
        extra.extend(str(w) for w in data["words"])

    custom_file = data.get("custom_blacklist_file", DEFAULT_CUSTOM_BLACKLIST)
    custom_path = (config_dir / custom_file).resolve()
    stats_file = data.get("stats_file", DEFAULT_STATS_FILE)
    stats_path = (config_dir / stats_file).resolve()

    blocklist = load_blocklist(
        config_dir=config_dir,
        wordlist_file=data.get("wordlist_file"),
        custom_blacklist_file=custom_file,
        extra_words=extra,
    )

    if blocklist.total == 0:
        raise ValueError("No blocked words loaded. Set wordlist_file or extra_words in config.")

    return Settings(
        config_path=config_path,
        custom_blacklist_path=custom_path,
        stats_path=stats_path,
        stats_chart_days=int(data.get("stats_chart_days", 14)),
        blocklist=blocklist,
        cooldown_seconds=float(data.get("cooldown_seconds", 3.0)),
        model_size=str(data.get("model_size", "small.en")),
        compute_type=str(data.get("compute_type", "int8")),
        sample_rate=int(data.get("sample_rate", 16000)),
        min_speech_seconds=float(data.get("min_speech_seconds", 0.8)),
        max_chunk_seconds=float(data.get("max_chunk_seconds", 4.0)),
        energy_threshold=float(data.get("energy_threshold", 0.015)),
        silence_duration_seconds=float(data.get("silence_duration_seconds", 0.7)),
        beep_volume=int(data.get("beep_volume", 10)),
    )
