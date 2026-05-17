from __future__ import annotations

import sys
import time
from collections import deque
from threading import Event
from typing import Callable, Optional

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from swear_detector.beep import play_beep
from swear_detector.config import Settings
from swear_detector.matcher import find_profanity

EventCallback = Callable[..., None]


class SwearDetector:
    def __init__(
        self,
        settings: Settings,
        on_event: Optional[EventCallback] = None,
    ) -> None:
        self.settings = settings
        self._on_event = on_event
        self._last_beep = 0.0
        self._model: Optional[WhisperModel] = None

    def _emit(self, kind: str, **payload: object) -> None:
        if self._on_event:
            self._on_event(kind, **payload)
            return

        if kind == "status":
            print(payload.get("message", ""))
        elif kind == "ready":
            bl = self.settings.blocklist
            print(
                f"Watching {bl.total} blocked terms "
                f"({len(bl.words)} words, {len(bl.phrases)} phrases)"
            )
        elif kind == "calibrated":
            print(
                f"Mic calibrated — sensitivity {payload.get('threshold', 0):.4f} "
                f"(room noise {payload.get('noise_floor', 0):.4f})"
            )
        elif kind == "heard":
            print(f"Heard: {payload.get('text', '')}")
        elif kind == "hit":
            print(
                f"\n>>> Detected '{payload.get('match')}' in: "
                f"{payload.get('text')!r}"
            )
            print(">>> BEEP!")
        elif kind == "listening":
            print("Listening... (Ctrl+C to stop)")
        elif kind == "stopped":
            print("\nStopped.")

    def ensure_model(self) -> None:
        if self._model is not None:
            return

        s = self.settings
        self._emit(
            "status",
            message=f"Loading Whisper '{s.model_size}' (first run may download)...",
        )
        self._model = WhisperModel(
            s.model_size,
            device="cpu",
            compute_type=s.compute_type,
        )
        self._emit("ready", blocklist=self.settings.blocklist)

    @staticmethod
    def _chunk_energy(audio: np.ndarray) -> float:
        if audio.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(np.square(audio.astype(np.float32)))))

    @staticmethod
    def _prepare_audio(audio: np.ndarray) -> np.ndarray:
        """Boost quiet MacBook mics so Whisper gets a usable signal."""
        audio = audio.astype(np.float32, copy=False)
        peak = float(np.max(np.abs(audio)))
        if peak < 1e-6:
            return audio
        target_peak = 0.35
        if peak < target_peak:
            audio = audio * (target_peak / peak)
        return np.clip(audio, -1.0, 1.0)

    def _calibrate_threshold(
        self, stream: sd.InputStream, block_size: int, blocks: int = 12
    ) -> float:
        """Measure room noise and pick a sensitivity that works on quiet built-in mics."""
        samples: list[float] = []
        for _ in range(blocks):
            block, _overflowed = stream.read(block_size)
            samples.append(self._chunk_energy(block[:, 0]))

        noise_floor = float(np.median(samples))
        config_floor = self.settings.energy_threshold
        # Quiet Mac mics often sit around 0.001–0.005 RMS when speaking.
        threshold = max(config_floor, noise_floor * 4.0, 0.002)
        threshold = min(threshold, 0.02)
        return threshold, noise_floor

    def _transcribe(self, audio: np.ndarray) -> str:
        if audio.size == 0 or self._model is None:
            return ""

        audio = self._prepare_audio(audio)
        segments, _ = self._model.transcribe(
            audio,
            language="en",
            vad_filter=False,
            beam_size=1,
            best_of=1,
            temperature=0.0,
        )
        return " ".join(segment.text.strip() for segment in segments if segment.text).strip()

    def _maybe_punish(self, transcript: str) -> None:
        if not transcript:
            return

        match = find_profanity(transcript, self.settings.blocklist)
        if not match:
            return

        now = time.monotonic()
        if now - self._last_beep < self.settings.cooldown_seconds:
            return

        self._last_beep = now
        self._emit("hit", match=match, text=transcript)
        from swear_detector.stats import record_hit

        record_hit(self.settings.stats_path, match, transcript)
        self._emit("beep")
        if not self._on_event:
            play_beep(self.settings.beep_volume)

    def _process_chunk(
        self,
        audio: np.ndarray,
        threshold: float,
    ) -> None:
        if len(audio) == 0:
            return

        energy = self._chunk_energy(audio)
        if energy < threshold * 0.35:
            return

        transcript = self._transcribe(audio)
        if transcript:
            self._emit("heard", text=transcript)
        self._maybe_punish(transcript)

    def run(self, stop_event: Optional[Event] = None) -> None:
        self.ensure_model()
        s = self.settings
        block_duration = 0.1
        block_size = int(s.sample_rate * block_duration)
        max_blocks = max(1, int(s.max_chunk_seconds / block_duration))
        min_blocks = max(1, int(s.min_speech_seconds / block_duration))
        flush_interval = max(1.8, s.min_speech_seconds + 0.5)

        ring: deque[np.ndarray] = deque(maxlen=max_blocks)
        last_flush = time.monotonic()

        self._emit("listening")

        try:
            with sd.InputStream(
                samplerate=s.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=block_size,
            ) as stream:
                self._emit("status", message="Calibrating mic for your room…")
                threshold, noise_floor = self._calibrate_threshold(stream, block_size)
                self._emit(
                    "calibrated",
                    threshold=threshold,
                    noise_floor=noise_floor,
                )

                while stop_event is None or not stop_event.is_set():
                    block, overflowed = stream.read(block_size)
                    if overflowed:
                        self._emit("status", message="Mic buffer overflow — still listening.")

                    ring.append(block[:, 0].copy())
                    now = time.monotonic()

                    if now - last_flush < flush_interval:
                        continue
                    if len(ring) < min_blocks:
                        continue

                    audio = np.concatenate(list(ring))
                    ring.clear()
                    last_flush = now
                    self._process_chunk(audio, threshold)

        except KeyboardInterrupt:
            self._emit("stopped")
            sys.exit(0)
        finally:
            self._emit("stopped")
