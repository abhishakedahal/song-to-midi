"""Stage B (part 1): Tempo and tempo-change estimation from drum/mix audio."""

from __future__ import annotations

import librosa
import numpy as np

from engine.config import MusicConfig
from engine.types import TempoPoint


def compute_percussive_onset_envelope(
    drums_mono: np.ndarray,
    mix_mono: np.ndarray,
    sample_rate: int,
    hop_length: int = 512,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute combined drum-focused onset envelope plus low (kick) and mid (snare) envelopes."""
    drum_env = librosa.onset.onset_strength(y=drums_mono, sr=sample_rate, hop_length=hop_length)

    S_drum = np.abs(librosa.stft(drums_mono, n_fft=2048, hop_length=hop_length))
    freqs = librosa.fft_frequencies(sr=sample_rate, n_fft=2048)

    low_mask = (freqs >= 30.0) & (freqs <= 160.0)
    mid_mask = (freqs > 160.0) & (freqs <= 2500.0)

    low_flux = np.maximum(0.0, np.diff(np.log1p(10.0 * S_drum[low_mask]), axis=1, prepend=0.0)).mean(axis=0)
    mid_flux = np.maximum(0.0, np.diff(np.log1p(10.0 * S_drum[mid_mask]), axis=1, prepend=0.0)).mean(axis=0)

    if mix_mono is not None and mix_mono.shape == drums_mono.shape:
        mix_env = librosa.onset.onset_strength(y=mix_mono, sr=sample_rate, hop_length=hop_length)
        n = min(len(drum_env), len(mix_env), len(low_flux))
        combined = 0.78 * drum_env[:n] + 0.22 * mix_env[:n]
    else:
        n = min(len(drum_env), len(low_flux))
        combined = drum_env[:n]

    def _norm(arr: np.ndarray) -> np.ndarray:
        peak = float(np.max(arr)) if arr.size else 0.0
        return (arr / peak).astype(np.float32) if peak > 1e-8 else arr.astype(np.float32)

    return _norm(combined), _norm(low_flux[:n]), _norm(mid_flux[:n])


def estimate_tempo_and_changes(
    onset_env: np.ndarray,
    sample_rate: int,
    hop_length: int = 512,
    config: MusicConfig | None = None,
) -> tuple[float, float, list[TempoPoint], bool]:
    """Estimate global BPM, tempo confidence, local tempo trajectory, and whether tempo varies."""
    cfg = config or MusicConfig()
    duration_sec = len(onset_env) * hop_length / sample_rate
    if len(onset_env) < 16 or duration_sec < 1.5:
        return 120.0, 0.2, [TempoPoint(time_seconds=0.0, bpm=120.0)], False

    # Global tempogram-based BPM estimation
    tempogram = librosa.feature.tempogram(
        onset_envelope=onset_env,
        sr=sample_rate,
        hop_length=hop_length,
        win_length=384,
    )
    tempo_freqs = librosa.tempo_frequencies(tempogram.shape[0], sr=sample_rate, hop_length=hop_length)
    valid_mask = (tempo_freqs >= cfg.min_bpm) & (tempo_freqs <= cfg.max_bpm)
    if not np.any(valid_mask):
        return 120.0, 0.2, [TempoPoint(time_seconds=0.0, bpm=120.0)], False

    mean_tg = np.mean(tempogram, axis=1)
    # Apply mild prior favouring common drum tempos around 85-150 BPM to reduce half/double-time errors
    prior = np.exp(-0.5 * ((np.log2(np.maximum(tempo_freqs, 1.0) / 118.0)) / 0.55) ** 2)
    scored_tg = mean_tg * prior
    masked_scores = np.where(valid_mask, scored_tg, -1.0)
    best_idx = int(np.argmax(masked_scores))
    global_bpm = float(tempo_freqs[best_idx])

    # Confidence from peak-to-median contrast in valid tempogram range
    valid_scores = mean_tg[valid_mask]
    med = float(np.median(valid_scores)) + 1e-8
    confidence = float(np.clip((mean_tg[best_idx] / med - 1.0) / 4.0, 0.05, 0.99))

    # Local tempo tracking across windows to detect ritardando / accelerando / live-drummer drift
    tempo_points: list[TempoPoint] = []
    if cfg.track_tempo_changes and duration_sec >= 8.0:
        frames_per_sec = sample_rate / hop_length
        win_frames = max(int(6.0 * frames_per_sec), int(cfg.tempo_window_bars * (60.0 / max(global_bpm, 40.0)) * 4.0 * frames_per_sec))
        step_frames = max(int(3.0 * frames_per_sec), win_frames // 2)

        # Restrict local search near global_bpm (+/- 25%) to avoid sudden octave jumps in quiet sections
        local_mask = valid_mask & (tempo_freqs >= global_bpm * 0.78) & (tempo_freqs <= global_bpm * 1.25)
        if not np.any(local_mask):
            local_mask = valid_mask

        for start in range(0, max(1, tempogram.shape[1] - win_frames // 2), step_frames):
            end = min(tempogram.shape[1], start + win_frames)
            if end - start < 8:
                continue
            local_mean = np.mean(tempogram[:, start:end], axis=1)
            local_masked = np.where(local_mask, local_mean, -1.0)
            local_bpm = float(tempo_freqs[int(np.argmax(local_masked))])
            t_sec = float((start + (end - start) / 2.0) * hop_length / sample_rate)
            tempo_points.append(TempoPoint(time_seconds=round(t_sec, 3), bpm=round(local_bpm, 2)))

    if not tempo_points:
        tempo_points = [TempoPoint(time_seconds=0.0, bpm=round(global_bpm, 2))]

    bpms = np.array([p.bpm for p in tempo_points], dtype=np.float32)
    is_variable = bool(len(bpms) >= 3 and (np.std(bpms) > 1.8 or (np.max(bpms) - np.min(bpms)) > 4.0))

    # Snap near-integer BPM when confidence is solid and tempo is constant (common in DAW/electronic music)
    if not is_variable and abs(global_bpm - round(global_bpm)) < 0.25:
        global_bpm = float(round(global_bpm))

    return round(global_bpm, 2), round(confidence, 3), tempo_points, is_variable

