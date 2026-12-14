"""Unit tests for Stage B tempo/beat estimation and Section 6 quantisation."""

from __future__ import annotations

import numpy as np

from engine.evaluation.synthetic_dataset import generate_synthetic_song
from engine.music.beat_tracking import analyze_musical_grid
from engine.music.quantization import quantize_events
from engine.types import DrumClass, DrumHit, MusicalGrid, SeparatedStems, Subdivision, BarPosition


def test_tempo_and_beat_estimation_on_synthetic_rock():
    song = generate_synthetic_song(genre="rock", bpm=124.0, num_bars=8, seed=7, mix_interference_level=0.25)
    stems = SeparatedStems(
        drums=song.drums_stereo,
        drums_mono=np.mean(song.drums_stereo, axis=0),
        mix_mono=np.mean(song.mix_stereo, axis=0),
        sample_rate=song.sample_rate,
        backend="synthetic",
        model_name="synthetic",
    )
    duration = stems.drums_mono.shape[0] / stems.sample_rate
    grid = analyze_musical_grid(stems, duration_seconds=duration)

    # Allow exact BPM or half/double-time tolerance? At 124 BPM rock with prior, should be close to 124.
    assert abs(grid.bpm - 124.0) <= 3.0
    assert grid.time_signature == (4, 4)
    assert len(grid.bars) >= 6


def test_triplet_subdivision_detection_preserves_swing_grooves():
    bpm = 120.0
    beat_dur = 60.0 / bpm
    beats = [i * beat_dur for i in range(9)]
    bars = [
        BarPosition(bar_index=0, start_seconds=0.0, end_seconds=4 * beat_dur, beats=4),
        BarPosition(bar_index=1, start_seconds=4 * beat_dur, end_seconds=8 * beat_dur, beats=4),
    ]
    grid = MusicalGrid(
        bpm=bpm,
        time_signature=(4, 4),
        beat_times=beats,
        downbeat_times=[0.0, 4 * beat_dur],
        bars=bars,
        subdivision=Subdivision.AUTO,
    )

    # Pure triplet swing ride pattern (beat + 2/3 beat)
    events = []
    for b in range(8):
        events.append(
            DrumHit(id=f"r_{b}_0", instrument=DrumClass.RIDE, time_seconds=b * beat_dur, confidence=0.9, velocity=95)
        )
        events.append(
            DrumHit(
                id=f"r_{b}_2",
                instrument=DrumClass.RIDE,
                time_seconds=(b + 2.0 / 3.0) * beat_dur,
                confidence=0.9,
                velocity=85,
            )
        )

    q_events, q_grid = quantize_events(events, grid, strength_override=1.0)
    assert q_grid.subdivision in (Subdivision.EIGHTH_TRIPLET, Subdivision.SIXTEENTH_TRIPLET)
    # Verify the 2/3 beat hit stays at 2/3 of a beat (not forced to 3/4 = 0.75!)
    second_hit = q_events[1]
    assert abs((second_hit.effective_time() / beat_dur) - (2.0 / 3.0)) < 0.02


def test_quantize_strength_zero_preserves_raw_timing():
    grid = MusicalGrid(
        bpm=120.0,
        time_signature=(4, 4),
        beat_times=[0.0, 0.5, 1.0, 1.5, 2.0],
        downbeat_times=[0.0],
        bars=[BarPosition(bar_index=0, start_seconds=0.0, end_seconds=2.0, beats=4)],
        subdivision=Subdivision.SIXTEENTH,
    )
    raw_t = 0.273
    hit = DrumHit(id="h1", instrument=DrumClass.SNARE, time_seconds=raw_t, confidence=0.9, velocity=100)

    q_zero, _ = quantize_events([hit], grid, subdivision_override=Subdivision.SIXTEENTH, strength_override=0.0)
    assert abs(q_zero[0].effective_time() - raw_t) < 1e-5

    q_full, _ = quantize_events([hit], grid, subdivision_override=Subdivision.SIXTEENTH, strength_override=1.0)
    assert abs(q_full[0].effective_time() - 0.25) < 1e-4

