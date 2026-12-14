"""Standard MIDI file generator compatible with Ableton Live Drum Rack and multi-track workflows."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import mido

from engine.config import MidiConfig
from engine.midi.mapping import SEPARATE_TRACK_GROUPS, get_midi_note, resolve_midi_mapping
from engine.music.quantization import time_to_beat_coordinate
from engine.types import DrumHit, MidiOutputMode, MusicalGrid


@dataclass(slots=True)
class ScheduledMidiNote:
    """Resolved MIDI note event in absolute ticks."""

    pitch: int
    start_tick: int
    end_tick: int
    velocity: int
    channel: int = 9  # MIDI channel 10 (0-indexed 9)


def _seconds_to_ticks(
    time_seconds: float,
    grid: MusicalGrid,
    ticks_per_beat: int,
) -> int:
    beat_coord = max(0.0, time_to_beat_coordinate(time_seconds, grid))
    return max(0, int(round(beat_coord * ticks_per_beat)))


def _duration_seconds_to_ticks(
    duration_seconds: float,
    bpm: float,
    ticks_per_beat: int,
    default_beats: float,
) -> int:
    beats = duration_seconds * (max(bpm, 20.0) / 60.0)
    beats = max(0.08, min(4.0, beats if beats > 0 else default_beats))
    return max(12, int(round(beats * ticks_per_beat)))


def _prepare_notes(
    events: list[DrumHit],
    grid: MusicalGrid,
    mapping: dict[str, int],
    cfg: MidiConfig,
) -> list[ScheduledMidiNote]:
    raw_notes: list[ScheduledMidiNote] = []
    tpb = int(cfg.ticks_per_beat)

    for ev in events:
        t_sec = max(0.0, ev.effective_time())
        start_tick = _seconds_to_ticks(t_sec, grid, tpb)
        dur_ticks = _duration_seconds_to_ticks(
            ev.duration_seconds,
            grid.bpm,
            tpb,
            cfg.default_note_duration_beats,
        )
        pitch = get_midi_note(ev.instrument, mapping)
        velocity = max(cfg.min_velocity, min(cfg.max_velocity, int(ev.velocity)))
        raw_notes.append(
            ScheduledMidiNote(
                pitch=pitch,
                start_tick=start_tick,
                end_tick=start_tick + dur_ticks,
                velocity=velocity,
                channel=9,
            )
        )

    # Sort and deduplicate identical pitches firing inside deduplicate_window_ticks
    raw_notes.sort(key=lambda n: (n.start_tick, n.pitch, -n.velocity))
    deduped: list[ScheduledMidiNote] = []
    last_tick_by_pitch: dict[int, int] = {}

    for note in raw_notes:
        prev_idx = last_tick_by_pitch.get(note.pitch)
        if prev_idx is not None:
            prev = deduped[prev_idx]
            if abs(note.start_tick - prev.start_tick) <= cfg.deduplicate_window_ticks:
                if note.velocity > prev.velocity:
                    deduped[prev_idx] = note
                continue
        last_tick_by_pitch[note.pitch] = len(deduped)
        deduped.append(note)

    # Prevent overlapping same-pitch note_on before note_off (important for Ableton Drum Rack choke/retrigger)
    by_pitch: dict[int, list[ScheduledMidiNote]] = {}
    for note in deduped:
        by_pitch.setdefault(note.pitch, []).append(note)
    for pitch_notes in by_pitch.values():
        for i in range(len(pitch_notes) - 1):
            curr = pitch_notes[i]
            nxt = pitch_notes[i + 1]
            if curr.end_tick >= nxt.start_tick:
                curr.end_tick = max(curr.start_tick + 8, nxt.start_tick - 2)

    return deduped


def _compute_clip_end_tick(
    notes: list[ScheduledMidiNote],
    grid: MusicalGrid,
    ticks_per_beat: int,
) -> int:
    beats_per_bar = max(1, int(grid.time_signature[0]))
    ticks_per_bar = beats_per_bar * ticks_per_beat
    num_bars = len(grid.bars)
    if notes:
        max_note_tick = max(n.end_tick for n in notes)
        bars_needed = max(num_bars, int(math.ceil(max_note_tick / max(1, ticks_per_bar))))
    else:
        bars_needed = max(1, num_bars)
    return max(ticks_per_bar, bars_needed * ticks_per_bar)


def _write_notes_to_track(
    track: mido.MidiTrack,
    notes: list[ScheduledMidiNote],
    clip_end_tick: int,
    tempo_events: list[tuple[int, int]] | None = None,
    time_sig: tuple[int, int] | None = None,
) -> None:
    """Convert absolute-tick notes and optional meta events into delta-time MIDI track messages."""
    # (tick, order, message) where order ensures meta < note_off < note_on at same tick
    timeline: list[tuple[int, int, mido.Message | mido.MetaMessage]] = []

    if time_sig is not None:
        num, den = time_sig
        timeline.append(
            (
                0,
                0,
                mido.MetaMessage(
                    "time_signature",
                    numerator=int(num),
                    denominator=int(den),
                    clocks_per_click=24,
                    notated_32nd_notes_per_beat=8,
                    time=0,
                ),
            )
        )

    if tempo_events:
        for t_tick, tempo_us in tempo_events:
            timeline.append((max(0, t_tick), 0, mido.MetaMessage("set_tempo", tempo=int(tempo_us), time=0)))

    for n in notes:
        timeline.append(
            (n.start_tick, 2, mido.Message("note_on", note=n.pitch, velocity=n.velocity, channel=n.channel, time=0))
        )
        timeline.append(
            (n.end_tick, 1, mido.Message("note_off", note=n.pitch, velocity=0, channel=n.channel, time=0))
        )

    timeline.sort(key=lambda item: (item[0], item[1]))

    current_tick = 0
    for abs_tick, _, msg in timeline:
        delta = max(0, abs_tick - current_tick)
        msg.time = delta
        track.append(msg)
        current_tick += delta

    end_delta = max(0, clip_end_tick - current_tick)
    track.append(mido.MetaMessage("end_of_track", time=end_delta))


def _build_tempo_events(grid: MusicalGrid, ticks_per_beat: int) -> list[tuple[int, int]]:
    base_tempo = mido.bpm2tempo(max(20.0, float(grid.bpm)))
    events: list[tuple[int, int]] = [(0, base_tempo)]
    if grid.is_variable_tempo and len(grid.tempo_changes) > 1:
        last_bpm = grid.bpm
        for tp in grid.tempo_changes:
            if abs(tp.bpm - last_bpm) >= 1.5 and tp.time_seconds > 0.25:
                tick = _seconds_to_ticks(tp.time_seconds, grid, ticks_per_beat)
                if tick > 0:
                    events.append((tick, mido.bpm2tempo(max(20.0, float(tp.bpm)))))
                    last_bpm = tp.bpm
    return events


def generate_midi_file(
    events: list[DrumHit],
    grid: MusicalGrid,
    output_path: str | Path,
    mode: MidiOutputMode = MidiOutputMode.SINGLE_TRACK,
    custom_mapping: dict[str, int] | None = None,
    config: MidiConfig | None = None,
    track_name: str = "AI Drum Transcription",
) -> Path:
    """Generate a standard .mid file (Single Track or Separate Drum Tracks) for Ableton Live."""
    cfg = config or MidiConfig()
    mapping = resolve_midi_mapping(custom_mapping or cfg.gm_mapping)
    tpb = int(cfg.ticks_per_beat)

    mid = mido.MidiFile(type=1, ticks_per_beat=tpb)
    tempo_events = _build_tempo_events(grid, tpb)
    all_notes = _prepare_notes(events, grid, mapping, cfg)
    clip_end_tick = _compute_clip_end_tick(all_notes, grid, tpb)

    if mode == MidiOutputMode.SINGLE_TRACK:
        track = mido.MidiTrack()
        track.append(mido.MetaMessage("track_name", name=track_name, time=0))
        _write_notes_to_track(
            track=track,
            notes=all_notes,
            clip_end_tick=clip_end_tick,
            tempo_events=tempo_events,
            time_sig=grid.time_signature,
        )
        mid.tracks.append(track)
    else:
        # Conductor track with tempo & time signature
        conductor = mido.MidiTrack()
        conductor.append(mido.MetaMessage("track_name", name=f"{track_name} (Tempo)", time=0))
        _write_notes_to_track(
            track=conductor,
            notes=[],
            clip_end_tick=clip_end_tick,
            tempo_events=tempo_events,
            time_sig=grid.time_signature,
        )
        mid.tracks.append(conductor)

        # Individual drum tracks by instrument group
        for group_name, group_classes in SEPARATE_TRACK_GROUPS.items():
            group_events = [ev for ev in events if ev.instrument in group_classes]
            if not group_events:
                continue
            group_notes = _prepare_notes(group_events, grid, mapping, cfg)
            track = mido.MidiTrack()
            track.append(mido.MetaMessage("track_name", name=group_name, time=0))
            _write_notes_to_track(
                track=track,
                notes=group_notes,
                clip_end_tick=clip_end_tick,
            )
            mid.tracks.append(track)

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(out_path))
    return out_path

