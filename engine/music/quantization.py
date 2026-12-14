"""Stage F (grid alignment): Musical subdivision selection, swing awareness, and quantisation."""

from __future__ import annotations

import copy
import math

import numpy as np

from engine.config import QuantizationConfig
from engine.types import DrumHit, MusicalGrid, Subdivision

SUBDIVISION_STEPS_PER_BEAT: dict[Subdivision, int] = {
    Subdivision.QUARTER: 1,
    Subdivision.EIGHTH: 2,
    Subdivision.SIXTEENTH: 4,
    Subdivision.THIRTY_SECOND: 8,
    Subdivision.EIGHTH_TRIPLET: 3,
    Subdivision.SIXTEENTH_TRIPLET: 6,
}

# Complexity penalty prevents over-subdividing a clean 1/8 or 1/16 groove into 1/32
_SUBDIVISION_PENALTY: dict[Subdivision, float] = {
    Subdivision.QUARTER: 0.000,
    Subdivision.EIGHTH: 0.008,
    Subdivision.EIGHTH_TRIPLET: 0.015,
    Subdivision.SIXTEENTH: 0.022,
    Subdivision.SIXTEENTH_TRIPLET: 0.036,
    Subdivision.THIRTY_SECOND: 0.048,
}


def time_to_beat_coordinate(time_seconds: float, grid: MusicalGrid) -> float:
    """Convert an absolute timestamp (seconds) into a continuous beat coordinate."""
    beats = grid.beat_times
    if not beats:
        return time_seconds * (grid.bpm / 60.0)
    if len(beats) == 1:
        beat_dur = 60.0 / max(grid.bpm, 20.0)
        return (time_seconds - beats[0]) / beat_dur

    if time_seconds <= beats[0]:
        first_dur = max(0.05, beats[1] - beats[0])
        return (time_seconds - beats[0]) / first_dur
    if time_seconds >= beats[-1]:
        last_dur = max(0.05, beats[-1] - beats[-2])
        return (len(beats) - 1) + (time_seconds - beats[-1]) / last_dur

    idx = int(np.searchsorted(beats, time_seconds, side="right")) - 1
    idx = max(0, min(idx, len(beats) - 2))
    dur = max(1e-4, beats[idx + 1] - beats[idx])
    return idx + (time_seconds - beats[idx]) / dur


def beat_coordinate_to_time(beat_coord: float, grid: MusicalGrid) -> float:
    """Convert a continuous beat coordinate back into absolute seconds."""
    beats = grid.beat_times
    if not beats:
        return beat_coord * (60.0 / max(grid.bpm, 20.0))
    if len(beats) == 1:
        beat_dur = 60.0 / max(grid.bpm, 20.0)
        return beats[0] + beat_coord * beat_dur

    if beat_coord <= 0.0:
        first_dur = max(0.05, beats[1] - beats[0])
        return beats[0] + beat_coord * first_dur
    if beat_coord >= len(beats) - 1:
        last_dur = max(0.05, beats[-1] - beats[-2])
        return beats[-1] + (beat_coord - (len(beats) - 1)) * last_dur

    idx = int(math.floor(beat_coord))
    frac = beat_coord - idx
    return beats[idx] + frac * (beats[idx + 1] - beats[idx])


def estimate_best_subdivision(
    events: list[DrumHit],
    grid: MusicalGrid,
) -> tuple[Subdivision, float]:
    """Select the cleanest musical subdivision (straight or triplet) and estimate swing ratio."""
    if not events:
        return Subdivision.SIXTEENTH, 0.5

    beat_coords = np.array(
        [time_to_beat_coordinate(ev.time_seconds, grid) for ev in events],
        dtype=np.float64,
    )
    weights = np.array(
        [max(0.2, ev.confidence * (ev.velocity / 127.0)) for ev in events],
        dtype=np.float64,
    )
    weights /= np.sum(weights)

    best_sub = Subdivision.SIXTEENTH
    best_cost = float("inf")

    for sub, steps in SUBDIVISION_STEPS_PER_BEAT.items():
        scaled = beat_coords * steps
        errors = np.abs(scaled - np.round(scaled)) / steps  # error in beats
        weighted_rms_err = float(np.sqrt(np.sum(weights * (errors**2))))
        cost = weighted_rms_err + _SUBDIVISION_PENALTY[sub]
        if cost < best_cost:
            best_cost = cost
            best_sub = sub

    # Estimate eighth-note swing ratio (positions near 0.5..0.75 of a beat)
    fracs = beat_coords - np.floor(beat_coords)
    offbeats = fracs[(fracs > 0.35) & (fracs < 0.78)]
    swing_ratio = float(np.median(offbeats)) if offbeats.size >= 4 else 0.5
    if best_sub == Subdivision.EIGHTH_TRIPLET and swing_ratio > 0.58:
        swing_ratio = round(swing_ratio, 3)
    elif abs(swing_ratio - 0.5) < 0.05:
        swing_ratio = 0.5
    else:
        swing_ratio = round(float(np.clip(swing_ratio, 0.5, 0.72)), 3)

    return best_sub, swing_ratio


def _find_bar_and_local_beat(time_seconds: float, grid: MusicalGrid) -> tuple[int, float]:
    """Return (bar_index, beat_within_bar) for a timestamp."""
    beats_per_bar = max(1, grid.time_signature[0])
    if not grid.bars:
        total_beats = time_seconds * (grid.bpm / 60.0)
        bar_idx = max(0, int(total_beats // beats_per_bar))
        return bar_idx, round(float(total_beats - bar_idx * beats_per_bar), 4)

    for bar in grid.bars:
        if bar.start_seconds <= time_seconds < bar.end_seconds:
            dur = max(1e-4, bar.end_seconds - bar.start_seconds)
            local_beat = ((time_seconds - bar.start_seconds) / dur) * bar.beats
            return bar.bar_index, round(float(local_beat), 4)

    if time_seconds < grid.bars[0].start_seconds:
        return 0, 0.0
    last = grid.bars[-1]
    dur = max(1e-4, last.end_seconds - last.start_seconds)
    extra_beats = ((time_seconds - last.start_seconds) / dur) * last.beats
    extra_bars = int(extra_beats // last.beats)
    return last.bar_index + extra_bars, round(float(extra_beats % last.beats), 4)


def quantize_events(
    events: list[DrumHit],
    grid: MusicalGrid,
    config: QuantizationConfig | None = None,
    subdivision_override: Subdivision | None = None,
    strength_override: float | None = None,
) -> tuple[list[DrumHit], MusicalGrid]:
    """Quantise drum events non-destructively onto the musical grid.

    Returns deep-copied updated DrumHit objects and an updated MusicalGrid
    reflecting the chosen or auto-estimated subdivision and swing ratio.
    """
    cfg = config or QuantizationConfig()
    strength = float(np.clip(cfg.strength if strength_override is None else strength_override, 0.0, 1.0))

    requested_sub = subdivision_override or grid.subdivision or cfg.subdivision
    auto_sub, swing_ratio = estimate_best_subdivision(events, grid)
    active_sub = auto_sub if requested_sub == Subdivision.AUTO else requested_sub
    steps_per_beat = SUBDIVISION_STEPS_PER_BEAT[active_sub]

    updated_grid = copy.deepcopy(grid)
    updated_grid.subdivision = active_sub
    updated_grid.swing_ratio = swing_ratio

    quantized: list[DrumHit] = []
    for hit in events:
        new_hit = copy.deepcopy(hit)
        raw_beat = time_to_beat_coordinate(hit.time_seconds, updated_grid)
        snapped_step = int(round(raw_beat * steps_per_beat))
        grid_beat = snapped_step / steps_per_beat
        grid_time = max(0.0, beat_coordinate_to_time(grid_beat, updated_grid))

        eff_strength = strength
        if (
            0.0 < strength < 1.0
            and hit.is_ghost
            and hit.velocity < cfg.preserve_ghost_timing_below_velocity
        ):
            eff_strength = strength * 0.65

        final_time = max(0.0, hit.time_seconds + eff_strength * (grid_time - hit.time_seconds))
        bar_idx, beat_in_bar = _find_bar_and_local_beat(final_time, updated_grid)

        new_hit.quantized_time_seconds = round(float(final_time), 5)
        new_hit.bar_index = bar_idx
        new_hit.beat_position = beat_in_bar
        new_hit.grid_step = snapped_step
        quantized.append(new_hit)

    quantized.sort(key=lambda h: (h.effective_time(), h.instrument.value))
    return quantized, updated_grid

