"""Shared domain models and enumerations for the AI Drum Transcriber."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class DrumClass(str, Enum):
    """Supported drum and percussion instrument classes."""

    KICK = "kick"
    SNARE = "snare"
    CLAP = "clap"
    CLOSED_HIHAT = "closed_hihat"
    PEDAL_HIHAT = "pedal_hihat"
    OPEN_HIHAT = "open_hihat"
    LOW_TOM = "low_tom"
    MID_TOM = "mid_tom"
    HIGH_TOM = "high_tom"
    CRASH = "crash"
    RIDE = "ride"
    SHAKER = "shaker"
    OTHER_PERCUSSION = "other_percussion"


ALL_DRUM_CLASSES: tuple[DrumClass, ...] = tuple(DrumClass)


class Subdivision(str, Enum):
    """Supported rhythmic grid subdivisions."""

    AUTO = "auto"
    QUARTER = "1/4"
    EIGHTH = "1/8"
    SIXTEENTH = "1/16"
    THIRTY_SECOND = "1/32"
    EIGHTH_TRIPLET = "1/8T"
    SIXTEENTH_TRIPLET = "1/16T"


class MidiOutputMode(str, Enum):
    """Supported MIDI export modes for Ableton Live."""

    SINGLE_TRACK = "single_track"
    SEPARATE_TRACKS = "separate_tracks"


class ProcessingState(str, Enum):
    """Pipeline execution states exposed to UI and Max for Live."""

    IDLE = "idle"
    LOADING_AUDIO = "loading_audio"
    SEPARATING_STEMS = "separating_stems"
    DETECTING_EVENTS = "detecting_events"
    CLASSIFYING_INSTRUMENTS = "classifying_instruments"
    RECONSTRUCTING_PATTERNS = "reconstructing_patterns"
    GENERATING_MIDI = "generating_midi"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass(slots=True)
class SilenceRegion:
    """Detected quiet/silent interval in an audio file."""

    start_seconds: float
    end_seconds: float
    mean_db: float


@dataclass(slots=True)
class AudioMetadata:
    """Signal characteristics and validation metadata for an input audio file."""

    file_path: str
    file_name: str
    format_name: str
    original_sample_rate: int
    sample_rate: int
    original_channels: int
    duration_seconds: float
    peak_db: float
    rms_db: float
    dynamic_range_db: float
    clipping_ratio: float
    file_hash: str
    silence_regions: list[SilenceRegion] = field(default_factory=list)
    waveform_peaks: list[float] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class LoadedAudio:
    """Standardised stereo/mono audio container (never modifies source file)."""

    samples: Any  # np.ndarray of shape (channels, num_samples), float32 in [-1, 1]
    mono: Any  # np.ndarray of shape (num_samples,), float32
    sample_rate: int
    metadata: AudioMetadata


@dataclass(slots=True)
class SeparatedStems:
    """Source-separated stems plus provenance information."""

    drums: Any  # np.ndarray of shape (channels, num_samples) or (num_samples,)
    drums_mono: Any  # np.ndarray of shape (num_samples,)
    mix_mono: Any  # np.ndarray of shape (num_samples,)
    sample_rate: int
    backend: str
    model_name: str
    used_fallback: bool = False
    cache_hit: bool = False
    warning: str | None = None


@dataclass(slots=True)
class TempoPoint:
    """Local tempo estimate at a given timestamp."""

    time_seconds: float
    bpm: float


@dataclass(slots=True)
class BarPosition:
    """Start/end bounds and meter of a musical bar."""

    bar_index: int
    start_seconds: float
    end_seconds: float
    beats: int


@dataclass(slots=True)
class MusicalGrid:
    """Estimated or user-overridden musical timing framework."""

    bpm: float
    time_signature: tuple[int, int]
    beat_times: list[float]
    downbeat_times: list[float]
    bars: list[BarPosition]
    subdivision: Subdivision
    swing_ratio: float = 0.5
    tempo_changes: list[TempoPoint] = field(default_factory=list)
    tempo_confidence: float = 0.0
    is_variable_tempo: bool = False


@dataclass(slots=True)
class OnsetCandidate:
    """Raw detected drum onset candidate prior to/alongside classification."""

    time_seconds: float
    strength: float
    peak_amplitude: float
    spectral_centroid_hz: float
    low_energy_ratio: float
    mid_energy_ratio: float
    high_energy_ratio: float
    decay_seconds: float


@dataclass(slots=True)
class DrumHit:
    """Classified drum event with timing, velocity, confidence, and grid alignment."""

    id: str
    instrument: DrumClass
    time_seconds: float
    confidence: float
    velocity: int
    duration_seconds: float = 0.1
    is_ghost: bool = False
    quantized_time_seconds: float | None = None
    bar_index: int | None = None
    beat_position: float | None = None
    grid_step: int | None = None
    source_onset_strength: float = 0.0

    def effective_time(self) -> float:
        """Return quantised time when available, otherwise raw onset time."""
        return (
            self.quantized_time_seconds
            if self.quantized_time_seconds is not None
            else self.time_seconds
        )


@dataclass(slots=True)
class SongSection:
    """Detected structural drum pattern section across the arrangement."""

    label: str
    start_bar: int
    end_bar: int
    start_seconds: float
    end_seconds: float
    pattern_id: int
    mean_density_hits_per_bar: float
    fill_bars: list[int] = field(default_factory=list)


@dataclass(slots=True)
class TranscriptionResult:
    """Complete serialisable transcription output."""

    job_id: str
    metadata: AudioMetadata
    musical_grid: MusicalGrid
    events: list[DrumHit]
    sections: list[SongSection]
    separation_backend: str
    separation_used_fallback: bool
    quantization_strength: float
    midi_mapping: dict[str, int]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert transcription result to JSON-serialisable dictionary."""
        return asdict(self)

