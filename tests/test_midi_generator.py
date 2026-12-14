"""Unit tests for Stage 7 MIDI generation (Single Track and Separate Tracks)."""

from __future__ import annotations

import mido

from engine.midi.generator import generate_midi_file
from engine.types import BarPosition, DrumClass, DrumHit, MidiOutputMode, MusicalGrid, Subdivision


def _sample_grid_and_hits() -> tuple[MusicalGrid, list[DrumHit]]:
    grid = MusicalGrid(
        bpm=128.0,
        time_signature=(4, 4),
        beat_times=[i * (60.0 / 128.0) for i in range(9)],
        downbeat_times=[0.0, 4 * (60.0 / 128.0)],
        bars=[
            BarPosition(bar_index=0, start_seconds=0.0, end_seconds=4 * (60.0 / 128.0), beats=4),
            BarPosition(bar_index=1, start_seconds=4 * (60.0 / 128.0), end_seconds=8 * (60.0 / 128.0), beats=4),
        ],
        subdivision=Subdivision.SIXTEENTH,
    )
    beat = 60.0 / 128.0
    hits = [
        # Simultaneous kick + crash + closed_hihat at t=0
        DrumHit(id="1", instrument=DrumClass.KICK, time_seconds=0.0, quantized_time_seconds=0.0, confidence=0.95, velocity=115),
        DrumHit(id="2", instrument=DrumClass.CRASH, time_seconds=0.0, quantized_time_seconds=0.0, confidence=0.90, velocity=110),
        DrumHit(id="3", instrument=DrumClass.CLOSED_HIHAT, time_seconds=0.0, quantized_time_seconds=0.0, confidence=0.88, velocity=85),
        # Duplicate kick within 2ms should be deduplicated
        DrumHit(id="3b", instrument=DrumClass.KICK, time_seconds=0.002, quantized_time_seconds=0.002, confidence=0.60, velocity=70),
        # Snare on beat 2
        DrumHit(id="4", instrument=DrumClass.SNARE, time_seconds=beat, quantized_time_seconds=beat, confidence=0.92, velocity=108),
        # Low tom on bar 2
        DrumHit(id="5", instrument=DrumClass.LOW_TOM, time_seconds=4 * beat, quantized_time_seconds=4 * beat, confidence=0.85, velocity=98),
    ]
    return grid, hits


def test_single_track_midi_preserves_simultaneous_and_deduplicates(tmp_path):
    grid, hits = _sample_grid_and_hits()
    out = generate_midi_file(hits, grid, tmp_path / "single.mid", mode=MidiOutputMode.SINGLE_TRACK)
    mid = mido.MidiFile(out)

    assert len(mid.tracks) == 1
    note_ons = [msg for msg in mid.tracks[0] if msg.type == "note_on" and msg.velocity > 0]
    pitches = sorted(m.note for m in note_ons)
    # Expected: Kick(36), Snare(38), Closed Hat(42), Low Tom(45), Crash(49) — duplicate kick removed
    assert pitches == [36, 38, 42, 45, 49]

    tempo_msgs = [msg for msg in mid.tracks[0] if msg.type == "set_tempo"]
    assert len(tempo_msgs) >= 1
    assert round(mido.tempo2bpm(tempo_msgs[0].tempo), 1) == 128.0


def test_separate_tracks_midi_groups_instruments_and_custom_mapping(tmp_path):
    grid, hits = _sample_grid_and_hits()
    custom_map = {"kick": 40}
    out = generate_midi_file(
        hits,
        grid,
        tmp_path / "sep.mid",
        mode=MidiOutputMode.SEPARATE_TRACKS,
        custom_mapping=custom_map,
    )
    mid = mido.MidiFile(out)

    track_names = [t.name for t in mid.tracks]
    assert "Kick" in track_names
    assert "Snare" in track_names
    assert "Hi-Hat" in track_names
    assert "Cymbals" in track_names
    assert "Toms" in track_names

    kick_track = next(t for t in mid.tracks if t.name == "Kick")
    kick_notes = [m.note for m in kick_track if m.type == "note_on" and m.velocity > 0]
    assert kick_notes == [40]

