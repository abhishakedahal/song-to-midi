"""Stage B (part 2): Beat, downbeat, time signature, and bar estimation."""

from __future__ import annotations

import librosa
import numpy as np

from engine.config import MusicConfig
from engine.music.tempo import compute_percussive_onset_envelope, estimate_tempo_and_changes
from engine.types import BarPosition, MusicalGrid, SeparatedStems, Subdivision, TempoPoint


def _sample_envelope_at_times(
    env: np.ndarray,
    times: np.ndarray,
    sample_rate: int,
    hop_length: int,
    window_frames: int = 2,
) -> np.ndarray:
    if len(env) == 0 or len(times) == 0:
        return np.zeros(len(times), dtype=np.float32)
    frames = librosa.time_to_frames(times, sr=sample_rate, hop_length=hop_length)
    vals = np.zeros(len(frames), dtype=np.float32)
    for i, f in enumerate(frames):
        lo = max(0, int(f) - window_frames)
        hi = min(len(env), int(f) + window_frames + 1)
        if hi > lo:
            vals[i] = float(np.max(env[lo:hi]))
    return vals


def _estimate_time_signature_and_phase(
    beat_times: np.ndarray,
    low_env: np.ndarray,
    mid_env: np.ndarray,
    sample_rate: int,
    hop_length: int,
    default_ts: tuple[int, int],
) -> tuple[tuple[int, int], int]:
    """Score candidate bar meters (4/4 vs 3/4) and downbeat phase using kick/snare accents."""
    if len(beat_times) < 6:
        return default_ts, 0

    kick_vals = _sample_envelope_at_times(low_env, beat_times, sample_rate, hop_length)
    snare_vals = _sample_envelope_at_times(mid_env, beat_times, sample_rate, hop_length)

    # Candidate 4/4 phase scoring: downbeat (0) strong kick, backbeats (1, 3) strong snare
    best_4_phase = 0
    best_4_score = -1e9
    for phase in range(4):
        idx = np.arange(len(beat_times))
        is_1 = (idx - phase) % 4 == 0
        is_3 = (idx - phase) % 4 == 2
        is_24 = ((idx - phase) % 4 == 1) | ((idx - phase) % 4 == 3)
        k1 = float(np.mean(kick_vals[is_1])) if np.any(is_1) else 0.0
        k3 = float(np.mean(kick_vals[is_3])) if np.any(is_3) else 0.0
        s24 = float(np.mean(snare_vals[is_24])) if np.any(is_24) else 0.0
        s1 = float(np.mean(snare_vals[is_1])) if np.any(is_1) else 0.0
        # Backbeat contrast + downbeat kick preference
        score = (k1 - float(np.mean(kick_vals[is_24])) * 0.5) + 0.35 * k3 + 0.65 * (s24 - s1 * 0.6)
        if score > best_4_score:
            best_4_score = score
            best_4_phase = phase

    # Candidate 3/4 phase scoring: downbeat (0) strong kick relative to beats 2 and 3
    best_3_phase = 0
    best_3_score = -1e9
    for phase in range(3):
        idx = np.arange(len(beat_times))
        is_1 = (idx - phase) % 3 == 0
        is_other = ~is_1
        k1 = float(np.mean(kick_vals[is_1])) if np.any(is_1) else 0.0
        k_other = float(np.mean(kick_vals[is_other])) if np.any(is_other) else 0.0
        score = (k1 - k_other) * 1.1
        if score > best_3_score:
            best_3_score = score
            best_3_phase = phase

    # Require clear 3/4 advantage before overriding default 4/4, since 4/4 backbeat is strong in pop/rock/EDM
    if default_ts == (3, 4) or best_3_score > best_4_score + 0.12:
        if default_ts == (4, 4) and best_3_score > best_4_score + 0.12:
            return (3, 4), best_3_phase
        if default_ts == (3, 4):
            return (3, 4), best_3_phase

    return default_ts, best_4_phase


def _build_constant_beats(
    bpm: float,
    duration_seconds: float,
    first_downbeat_seconds: float = 0.0,
) -> list[float]:
    beat_dur = 60.0 / max(bpm, 20.0)
    t = first_downbeat_seconds
    while t - beat_dur >= 0.0:
        t -= beat_dur
    beats: list[float] = []
    while t < duration_seconds + 1e-6:
        if t >= 0.0:
            beats.append(round(float(t), 5))
        t += beat_dur
    return beats


def build_bars_from_beats(
    beat_times: list[float],
    downbeat_phase: int,
    time_signature: tuple[int, int],
    bpm: float,
    duration_seconds: float,
) -> tuple[list[float], list[BarPosition]]:
    """Construct downbeat timestamps and BarPosition entries from beat timestamps."""
    beats_per_bar = max(1, int(time_signature[0]))
    if not beat_times:
        beat_dur = 60.0 / max(bpm, 20.0)
        bar_dur = beat_dur * beats_per_bar
        downbeats: list[float] = []
        bars: list[BarPosition] = []
        idx = 0
        t = 0.0
        while t < duration_seconds:
            downbeats.append(round(t, 5))
            bars.append(
                BarPosition(
                    bar_index=idx,
                    start_seconds=round(t, 5),
                    end_seconds=round(min(duration_seconds, t + bar_dur), 5),
                    beats=beats_per_bar,
                )
            )
            t += bar_dur
            idx += 1
        return downbeats, bars

    phase = downbeat_phase % beats_per_bar
    downbeats = [beat_times[i] for i in range(phase, len(beat_times), beats_per_bar)]
    if not downbeats:
        downbeats = [beat_times[0]]

    bars = []
    mean_beat_dur = (
        float(np.median(np.diff(beat_times))) if len(beat_times) >= 2 else 60.0 / max(bpm, 20.0)
    )
    for bar_idx, start_t in enumerate(downbeats):
        if bar_idx + 1 < len(downbeats):
            end_t = downbeats[bar_idx + 1]
        else:
            end_t = min(duration_seconds + mean_beat_dur, start_t + beats_per_bar * mean_beat_dur)
        bars.append(
            BarPosition(
                bar_index=bar_idx,
                start_seconds=round(float(start_t), 5),
                end_seconds=round(float(end_t), 5),
                beats=beats_per_bar,
            )
        )
    return [round(float(d), 5) for d in downbeats], bars


def analyze_musical_grid(
    stems: SeparatedStems,
    duration_seconds: float,
    config: MusicConfig | None = None,
    bpm_override: float | None = None,
    time_signature_override: tuple[int, int] | None = None,
    downbeat_override_seconds: float | None = None,
    subdivision_override: Subdivision | None = None,
) -> MusicalGrid:
    """Estimate BPM, beat positions, downbeats, bars, and tempo changes (with manual overrides)."""
    cfg = config or MusicConfig()
    hop_length = 512

    onset_env, low_env, mid_env = compute_percussive_onset_envelope(
        drums_mono=stems.drums_mono,
        mix_mono=stems.mix_mono,
        sample_rate=stems.sample_rate,
        hop_length=hop_length,
    )

    est_bpm, tempo_conf, tempo_points, is_variable = estimate_tempo_and_changes(
        onset_env=onset_env,
        sample_rate=stems.sample_rate,
        hop_length=hop_length,
        config=cfg,
    )

    bpm = float(bpm_override) if bpm_override and bpm_override > 0 else est_bpm
    if bpm_override and bpm_override > 0:
        is_variable = False
        tempo_points = [TempoPoint(time_seconds=0.0, bpm=round(bpm, 2))]
        tempo_conf = 1.0

    # Track beats via dynamic programming when audio has enough length; fall back to constant grid if tiny/silent
    beat_times: list[float] = []
    if len(onset_env) >= 16 and not (bpm_override and downbeat_override_seconds is not None):
        try:
            _, beat_frames = librosa.beat.beat_track(
                onset_envelope=onset_env,
                sr=stems.sample_rate,
                hop_length=hop_length,
                bpm=bpm,
                tightness=100.0 if is_variable else 260.0,
                trim=False,
            )
            beat_times = [
                round(float(t), 5)
                for t in librosa.frames_to_time(beat_frames, sr=stems.sample_rate, hop_length=hop_length)
                if 0.0 <= t <= duration_seconds + 0.05
            ]
        except Exception:
            beat_times = []

    if len(beat_times) < 2 or (bpm_override and downbeat_override_seconds is not None):
        anchor = float(downbeat_override_seconds or 0.0)
        beat_times = _build_constant_beats(bpm=bpm, duration_seconds=duration_seconds, first_downbeat_seconds=anchor)

    # Extend beat_times backward to 0 and forward to duration_seconds if beat tracker started late
    if beat_times:
        beat_dur = float(np.median(np.diff(beat_times))) if len(beat_times) >= 2 else 60.0 / bpm
        while beat_times[0] - beat_dur >= 0.0:
            beat_times.insert(0, round(beat_times[0] - beat_dur, 5))
        while beat_times[-1] + beat_dur <= duration_seconds:
            beat_times.append(round(beat_times[-1] + beat_dur, 5))

    beat_arr = np.asarray(beat_times, dtype=np.float32)
    est_ts, est_phase = _estimate_time_signature_and_phase(
        beat_times=beat_arr,
        low_env=low_env,
        mid_env=mid_env,
        sample_rate=stems.sample_rate,
        hop_length=hop_length,
        default_ts=cfg.default_time_signature,
    )

    time_signature = time_signature_override or est_ts

    if downbeat_override_seconds is not None and beat_times:
        # Find beat closest to user downbeat override and align phase
        nearest_idx = int(np.argmin(np.abs(beat_arr - float(downbeat_override_seconds))))
        phase = nearest_idx % max(1, time_signature[0])
    else:
        phase = est_phase

    downbeats, bars = build_bars_from_beats(
        beat_times=beat_times,
        downbeat_phase=phase,
        time_signature=time_signature,
        bpm=bpm,
        duration_seconds=duration_seconds,
    )

    return MusicalGrid(
        bpm=round(bpm, 2),
        time_signature=time_signature,
        beat_times=beat_times,
        downbeat_times=downbeats,
        bars=bars,
        subdivision=subdivision_override or Subdivision.AUTO,
        swing_ratio=0.5,
        tempo_changes=tempo_points,
        tempo_confidence=tempo_conf,
        is_variable_tempo=is_variable,
    )

