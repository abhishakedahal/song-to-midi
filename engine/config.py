"""Configuration loader and typed settings for the AI Drum Transcriber."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.types import DrumClass, MidiOutputMode, Subdivision

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "default_config.json"


@dataclass(slots=True)
class AudioConfig:
    target_sample_rate: int = 44100
    mono_for_analysis: bool = False
    max_duration_seconds: int = 900
    silence_threshold_db: float = -55.0
    min_silence_duration_sec: float = 0.5
    waveform_summary_points: int = 512


@dataclass(slots=True)
class SeparationConfig:
    enabled: bool = True
    backend: str = "demucs"
    model_name: str = "htdemucs"
    device: str = "auto"
    segment_seconds: float = 7.8
    overlap: float = 0.25
    shifts: int = 1
    fallback_to_hpss: bool = True
    cache_stems: bool = True
    cache_dir: str = ".cache/stems"


@dataclass(slots=True)
class MusicConfig:
    min_bpm: float = 55.0
    max_bpm: float = 210.0
    default_time_signature: tuple[int, int] = (4, 4)
    track_tempo_changes: bool = True
    tempo_window_bars: int = 4


@dataclass(slots=True)
class DetectionConfig:
    backend: str = "hybrid"
    confidence_threshold: float = 0.28
    min_inter_onset_sec: float = 0.028
    multi_label: bool = True
    detect_ghost_notes: bool = True
    ghost_note_threshold: float = 0.18
    crnn_weights_path: str = "models/weights/drum_crnn_v1.pt"


@dataclass(slots=True)
class QuantizationConfig:
    subdivision: Subdivision = Subdivision.AUTO
    strength: float = 1.0
    swing_tolerance: float = 0.18
    preserve_ghost_timing_below_velocity: int = 38


@dataclass(slots=True)
class MidiConfig:
    ticks_per_beat: int = 480
    default_mode: MidiOutputMode = MidiOutputMode.SINGLE_TRACK
    default_note_duration_beats: float = 0.25
    velocity_curve_gamma: float = 0.9
    min_velocity: int = 12
    max_velocity: int = 127
    deduplicate_window_ticks: int = 12
    gm_mapping: dict[str, int] = field(
        default_factory=lambda: {
            DrumClass.KICK.value: 36,
            DrumClass.SNARE.value: 38,
            DrumClass.CLAP.value: 39,
            DrumClass.CLOSED_HIHAT.value: 42,
            DrumClass.PEDAL_HIHAT.value: 44,
            DrumClass.OPEN_HIHAT.value: 46,
            DrumClass.LOW_TOM.value: 45,
            DrumClass.MID_TOM.value: 47,
            DrumClass.HIGH_TOM.value: 50,
            DrumClass.CRASH.value: 49,
            DrumClass.RIDE.value: 51,
            DrumClass.SHAKER.value: 70,
            DrumClass.OTHER_PERCUSSION.value: 56,
        }
    )


@dataclass(slots=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8742


@dataclass(slots=True)
class AppConfig:
    audio: AudioConfig = field(default_factory=AudioConfig)
    separation: SeparationConfig = field(default_factory=SeparationConfig)
    music: MusicConfig = field(default_factory=MusicConfig)
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    quantization: QuantizationConfig = field(default_factory=QuantizationConfig)
    midi: MidiConfig = field(default_factory=MidiConfig)
    server: ServerConfig = field(default_factory=ServerConfig)


def _update_dataclass(instance: Any, data: dict[str, Any]) -> None:
    for key, value in data.items():
        if not hasattr(instance, key):
            continue
        if key == "default_time_signature" and isinstance(value, list):
            setattr(instance, key, (int(value[0]), int(value[1])))
        elif key == "subdivision" and isinstance(value, str):
            setattr(instance, key, Subdivision(value))
        elif key == "default_mode" and isinstance(value, str):
            setattr(instance, key, MidiOutputMode(value))
        else:
            setattr(instance, key, value)


def load_config(config_path: str | Path | None = None) -> AppConfig:
    """Load application configuration from JSON, falling back to defaults."""
    cfg = AppConfig()
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    if not path.exists():
        return cfg

    raw = json.loads(path.read_text(encoding="utf-8"))
    if "audio" in raw:
        _update_dataclass(cfg.audio, raw["audio"])
    if "separation" in raw:
        _update_dataclass(cfg.separation, raw["separation"])
    if "music" in raw:
        _update_dataclass(cfg.music, raw["music"])
    if "detection" in raw:
        _update_dataclass(cfg.detection, raw["detection"])
    if "quantization" in raw:
        _update_dataclass(cfg.quantization, raw["quantization"])
    if "midi" in raw:
        _update_dataclass(cfg.midi, raw["midi"])
    if "server" in raw:
        _update_dataclass(cfg.server, raw["server"])
    return cfg

