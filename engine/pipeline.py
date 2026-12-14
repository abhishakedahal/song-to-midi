"""End-to-end drum transcription pipeline and post-analysis re-quantisation."""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from engine.audio.preprocessing import load_and_preprocess_audio
from engine.audio.separation import separate_drums
from engine.config import AppConfig, load_config
from engine.detection.arrangement import reconstruct_arrangement_sections
from engine.detection.classification import get_classifier
from engine.detection.onset_detection import detect_drum_onsets
from engine.midi.generator import generate_midi_file
from engine.midi.mapping import resolve_midi_mapping
from engine.music.beat_tracking import analyze_musical_grid, build_bars_from_beats
from engine.music.quantization import quantize_events
from engine.types import (
    MidiOutputMode,
    ProcessingState,
    Subdivision,
    TranscriptionResult,
)

ProgressCallback = Callable[[ProcessingState, float, str], None]


@dataclass(slots=True)
class TranscriptionOverrides:
    """User-configurable overrides for analysis, quantisation, and MIDI export."""

    bpm: float | None = None
    time_signature: tuple[int, int] | None = None
    downbeat_seconds: float | None = None
    subdivision: Subdivision | None = None
    quantization_strength: float | None = None
    separation_enabled: bool | None = None
    separation_backend: str | None = None
    detection_backend: str | None = None
    confidence_threshold: float | None = None
    detect_ghost_notes: bool | None = None
    midi_mapping: dict[str, int] | None = None


def transcribe_audio(
    file_path: str | Path,
    config: AppConfig | None = None,
    overrides: TranscriptionOverrides | None = None,
    progress_callback: ProgressCallback | None = None,
    job_id: str | None = None,
) -> TranscriptionResult:
    """Execute Stages A–F on an input audio file and return structured TranscriptionResult."""
    cfg = copy.deepcopy(config or load_config())
    ov = overrides or TranscriptionOverrides()
    jid = job_id or uuid.uuid4().hex[:12]

    if ov.separation_enabled is not None:
        cfg.separation.enabled = ov.separation_enabled
    if ov.separation_backend is not None:
        cfg.separation.backend = ov.separation_backend
    if ov.detection_backend is not None:
        cfg.detection.backend = ov.detection_backend
    if ov.confidence_threshold is not None:
        cfg.detection.confidence_threshold = float(ov.confidence_threshold)
    if ov.detect_ghost_notes is not None:
        cfg.detection.detect_ghost_notes = bool(ov.detect_ghost_notes)

    def _emit(state: ProcessingState, progress: float, msg: str) -> None:
        if progress_callback:
            progress_callback(state, progress, msg)

    # Stage A: Audio preprocessing & validation
    _emit(ProcessingState.LOADING_AUDIO, 0.05, "Loading and validating audio...")
    loaded = load_and_preprocess_audio(file_path, config=cfg.audio)
    warnings = list(loaded.metadata.warnings)

    # Stage C: Drum source separation
    _emit(ProcessingState.SEPARATING_STEMS, 0.20, "Separating drum stem...")
    stems = separate_drums(
        loaded,
        config=cfg.separation,
        progress_callback=lambda msg, frac: _emit(
            ProcessingState.SEPARATING_STEMS, 0.20 + 0.30 * frac, msg
        ),
    )
    if stems.warning:
        warnings.append(stems.warning)

    # Stage B + D: Musical grid & drum onset detection
    _emit(ProcessingState.DETECTING_EVENTS, 0.55, "Analysing tempo, beats, and drum onsets...")
    grid = analyze_musical_grid(
        stems=stems,
        duration_seconds=loaded.metadata.duration_seconds,
        config=cfg.music,
        bpm_override=ov.bpm,
        time_signature_override=ov.time_signature,
        downbeat_override_seconds=ov.downbeat_seconds,
        subdivision_override=ov.subdivision,
    )
    candidates = detect_drum_onsets(stems=stems, config=cfg.detection)

    # Stage E: Multi-label instrument classification
    _emit(ProcessingState.CLASSIFYING_INSTRUMENTS, 0.72, "Classifying drum instruments...")
    classifier = get_classifier(cfg.detection)
    raw_hits = classifier.classify(stems=stems, candidates=candidates, config=cfg.detection)

    # Stage F: Grid quantisation & arrangement reconstruction
    _emit(ProcessingState.RECONSTRUCTING_PATTERNS, 0.88, "Quantising and reconstructing arrangement...")
    strength = (
        cfg.quantization.strength
        if ov.quantization_strength is None
        else float(ov.quantization_strength)
    )
    quantized_hits, updated_grid = quantize_events(
        events=raw_hits,
        grid=grid,
        config=cfg.quantization,
        subdivision_override=ov.subdivision,
        strength_override=strength,
    )
    sections = reconstruct_arrangement_sections(quantized_hits, updated_grid)
    mapping = resolve_midi_mapping(ov.midi_mapping or cfg.midi.gm_mapping)

    return TranscriptionResult(
        job_id=jid,
        metadata=loaded.metadata,
        musical_grid=updated_grid,
        events=quantized_hits,
        sections=sections,
        separation_backend=stems.backend,
        separation_used_fallback=stems.used_fallback,
        quantization_strength=strength,
        midi_mapping=mapping,
        warnings=warnings,
    )


def requantize_result(
    result: TranscriptionResult,
    bpm: float | None = None,
    time_signature: tuple[int, int] | None = None,
    downbeat_seconds: float | None = None,
    subdivision: Subdivision | None = None,
    quantization_strength: float | None = None,
    midi_mapping: dict[str, int] | None = None,
) -> TranscriptionResult:
    """Update tempo, meter, subdivision, quantisation strength, or mapping without re-analysing audio."""
    updated = copy.deepcopy(result)
    grid = updated.musical_grid

    if bpm is not None and bpm > 0:
        beat_dur = 60.0 / float(bpm)
        anchor = (
            float(downbeat_seconds)
            if downbeat_seconds is not None
            else (grid.downbeat_times[0] if grid.downbeat_times else 0.0)
        )
        t = anchor
        while t - beat_dur >= 0.0:
            t -= beat_dur
        beats: list[float] = []
        while t <= updated.metadata.duration_seconds + 1e-6:
            if t >= 0.0:
                beats.append(round(float(t), 5))
            t += beat_dur
        grid.bpm = round(float(bpm), 2)
        grid.beat_times = beats
        grid.is_variable_tempo = False

    if time_signature is not None:
        grid.time_signature = (int(time_signature[0]), int(time_signature[1]))

    if bpm is not None or time_signature is not None or downbeat_seconds is not None:
        phase = 0
        if downbeat_seconds is not None and grid.beat_times:
            import numpy as np

            arr = np.asarray(grid.beat_times, dtype=np.float64)
            nearest = int(np.argmin(np.abs(arr - float(downbeat_seconds))))
            phase = nearest % max(1, grid.time_signature[0])
        downbeats, bars = build_bars_from_beats(
            beat_times=grid.beat_times,
            downbeat_phase=phase,
            time_signature=grid.time_signature,
            bpm=grid.bpm,
            duration_seconds=updated.metadata.duration_seconds,
        )
        grid.downbeat_times = downbeats
        grid.bars = bars

    strength = (
        updated.quantization_strength
        if quantization_strength is None
        else float(quantization_strength)
    )
    q_events, q_grid = quantize_events(
        events=updated.events,
        grid=grid,
        subdivision_override=subdivision or grid.subdivision,
        strength_override=strength,
    )
    updated.events = q_events
    updated.musical_grid = q_grid
    updated.quantization_strength = strength
    updated.sections = reconstruct_arrangement_sections(q_events, q_grid)
    if midi_mapping is not None:
        updated.midi_mapping = resolve_midi_mapping(midi_mapping)
    return updated


def export_transcription_midi(
    result: TranscriptionResult,
    output_path: str | Path,
    mode: MidiOutputMode = MidiOutputMode.SINGLE_TRACK,
    config: AppConfig | None = None,
) -> Path:
    """Export a TranscriptionResult to a standard .mid file."""
    cfg = config or load_config()
    return generate_midi_file(
        events=result.events,
        grid=result.musical_grid,
        output_path=output_path,
        mode=mode,
        custom_mapping=result.midi_mapping,
        config=cfg.midi,
        track_name=Path(result.metadata.file_name).stem,
    )

