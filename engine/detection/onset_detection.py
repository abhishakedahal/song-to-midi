"""Stage D: Multi-band drum onset detection and acoustic transient feature extraction."""

from __future__ import annotations

import librosa
import numpy as np
from scipy.ndimage import median_filter

from engine.config import DetectionConfig
from engine.types import OnsetCandidate, SeparatedStems


def _adaptive_peak_pick(
    curve: np.ndarray,
    threshold: float,
    wait_frames: int,
) -> np.ndarray:
    """Adaptive median-subtracted peak picking for sharp drum transients."""
    if curve.size < 3:
        return np.array([], dtype=int)
    peak = float(np.max(curve))
    if peak <= 1e-8:
        return np.array([], dtype=int)
    norm = curve / peak

    # Local adaptive baseline (approx +/- 150ms)
    win = max(5, wait_frames * 4)
    local_med = median_filter(norm, size=2 * win + 1, mode="nearest").astype(np.float32)
    delta = max(0.03, threshold * 0.25)

    peaks: list[int] = []
    last_idx = -wait_frames - 1
    for i in range(1, len(norm) - 1):
        if norm[i] >= norm[i - 1] and norm[i] > norm[i + 1]:
            if norm[i] >= threshold and (norm[i] - local_med[i]) >= delta:
                if i - last_idx >= wait_frames:
                    peaks.append(i)
                    last_idx = i
                elif peaks and norm[i] > norm[peaks[-1]]:
                    peaks[-1] = i
                    last_idx = i
    return np.asarray(peaks, dtype=int)


def _refine_onset_time(
    audio: np.ndarray,
    sample_rate: int,
    approx_time: float,
    lookback_sec: float = 0.015,
    lookahead_sec: float = 0.012,
) -> float:
    """Refine onset timestamp to exact sample-level energy rise before peak."""
    center = int(round(approx_time * sample_rate))
    lo = max(0, center - int(lookback_sec * sample_rate))
    hi = min(len(audio), center + int(lookahead_sec * sample_rate))
    if hi - lo < 16:
        return approx_time

    seg = np.abs(audio[lo:hi])
    peak_val = float(np.max(seg))
    if peak_val < 1e-6:
        return approx_time
    peak_pos = int(np.argmax(seg))
    # Walk backwards from local peak to 15% of local peak amplitude
    thresh = 0.15 * peak_val
    onset_pos = peak_pos
    while onset_pos > 0 and seg[onset_pos - 1] > thresh:
        onset_pos -= 1
    return float((lo + onset_pos) / sample_rate)


def _estimate_decay_seconds(
    audio: np.ndarray,
    sample_rate: int,
    onset_time: float,
    max_window_sec: float = 0.85,
) -> float:
    """Estimate amplitude decay time (-20 dB drop) after onset to distinguish open/closed hats & crashes."""
    start = max(0, int(round(onset_time * sample_rate)))
    end = min(len(audio), start + int(max_window_sec * sample_rate))
    if end - start < int(0.03 * sample_rate):
        return 0.08

    seg = np.abs(audio[start:end])
    hop = max(64, int(0.01 * sample_rate))
    env = np.array(
        [float(np.sqrt(np.mean(seg[i : i + hop] ** 2))) for i in range(0, len(seg) - hop + 1, hop)],
        dtype=np.float32,
    )
    if env.size == 0:
        return 0.08
    peak_idx = int(np.argmax(env[: min(6, len(env))]))
    peak_val = float(env[peak_idx])
    if peak_val < 1e-6:
        return 0.08
    target = peak_val * 0.12  # ~ -18.4 dB
    for j in range(peak_idx + 1, len(env)):
        if env[j] <= target:
            return round(float((j - peak_idx) * hop / sample_rate), 4)
    return round(float((len(env) - peak_idx) * hop / sample_rate), 4)


def detect_drum_onsets(
    stems: SeparatedStems,
    config: DetectionConfig | None = None,
) -> list[OnsetCandidate]:
    """Detect candidate drum onsets across low, mid, high, and full spectral bands.

    Combining multiple bands ensures overlapping hits (e.g., kick + hi-hat or snare + crash)
    remain detectable even when one drum dominates total RMS energy.
    """
    cfg = config or DetectionConfig()
    y = stems.drums_mono
    sr = stems.sample_rate
    if y.size < 256:
        return []

    hop_length = 256  # ~5.8 ms resolution at 44.1 kHz
    n_fft = 2048

    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop_length))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)

    # Log-compressed spectral flux per drum frequency zone
    log_S = np.log1p(12.0 * S)
    flux = np.maximum(0.0, np.diff(log_S, axis=1, prepend=log_S[:, :1]))

    low_mask = (freqs >= 25.0) & (freqs <= 180.0)
    mid_mask = (freqs > 180.0) & (freqs <= 2500.0)
    high_mask = (freqs > 2500.0) & (freqs <= min(16000.0, sr * 0.48))

    low_curve = flux[low_mask].mean(axis=0) if np.any(low_mask) else flux.mean(axis=0)
    mid_curve = flux[mid_mask].mean(axis=0) if np.any(mid_mask) else flux.mean(axis=0)
    high_curve = flux[high_mask].mean(axis=0) if np.any(high_mask) else flux.mean(axis=0)
    full_curve = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop_length)

    min_len = min(len(low_curve), len(mid_curve), len(high_curve), len(full_curve))
    low_curve = low_curve[:min_len]
    mid_curve = mid_curve[:min_len]
    high_curve = high_curve[:min_len]
    full_curve = full_curve[:min_len]

    wait_frames = max(2, int(round(cfg.min_inter_onset_sec * sr / hop_length)))
    base_thresh = cfg.ghost_note_threshold if cfg.detect_ghost_notes else cfg.confidence_threshold
    band_thresh = max(0.06, min(0.35, base_thresh * 0.55))

    low_peaks = _adaptive_peak_pick(low_curve, threshold=band_thresh, wait_frames=wait_frames)
    mid_peaks = _adaptive_peak_pick(mid_curve, threshold=band_thresh, wait_frames=wait_frames)
    high_peaks = _adaptive_peak_pick(high_curve, threshold=band_thresh * 0.9, wait_frames=wait_frames)
    full_peaks = _adaptive_peak_pick(full_curve, threshold=band_thresh * 0.9, wait_frames=wait_frames)

    all_frames = np.unique(np.concatenate([low_peaks, mid_peaks, high_peaks, full_peaks]))
    if all_frames.size == 0:
        return []

    def _norm_val(curve: np.ndarray, idx: int) -> float:
        mx = float(np.max(curve))
        return float(curve[idx] / mx) if mx > 1e-8 else 0.0

    # Cluster nearby detections within min_inter_onset_sec into a single onset candidate
    raw_times = librosa.frames_to_time(all_frames, sr=sr, hop_length=hop_length)
    clusters: list[list[int]] = []
    for frame_idx, t in zip(all_frames, raw_times):
        if not clusters:
            clusters.append([int(frame_idx)])
        else:
            prev_t = float(clusters[-1][-1] * hop_length / sr)
            if t - prev_t <= cfg.min_inter_onset_sec:
                clusters[-1].append(int(frame_idx))
            else:
                clusters.append([int(frame_idx)])

    candidates: list[OnsetCandidate] = []
    global_peak_amp = float(np.max(np.abs(y))) + 1e-8

    for cluster in clusters:
        # Choose frame with highest combined spectral flux in cluster
        best_frame = max(
            cluster,
            key=lambda f: max(
                _norm_val(full_curve, f),
                _norm_val(low_curve, f),
                _norm_val(mid_curve, f),
                _norm_val(high_curve, f),
            ),
        )
        approx_time = float(best_frame * hop_length / sr)
        refined_time = _refine_onset_time(y, sr, approx_time)

        # Measure energy ratios in a 40ms post-onset window
        s_idx = max(0, int(round(refined_time * sr)))
        e_idx = min(len(y), s_idx + int(0.045 * sr))
        seg = y[s_idx:e_idx]
        if seg.size < 32:
            continue

        peak_amp = float(np.max(np.abs(seg))) / global_peak_amp
        if peak_amp < 0.015:
            continue

        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
        spec_freqs = np.fft.rfftfreq(len(seg), d=1.0 / sr)
        total_e = float(np.sum(spec)) + 1e-12

        low_e = float(np.sum(spec[(spec_freqs >= 25.0) & (spec_freqs <= 180.0)])) / total_e
        mid_e = float(np.sum(spec[(spec_freqs > 180.0) & (spec_freqs <= 2500.0)])) / total_e
        high_e = float(np.sum(spec[spec_freqs > 2500.0])) / total_e
        centroid = float(np.sum(spec_freqs * spec) / total_e)

        strength = float(
            max(
                _norm_val(full_curve, best_frame),
                0.85 * _norm_val(low_curve, best_frame),
                0.85 * _norm_val(mid_curve, best_frame),
                0.80 * _norm_val(high_curve, best_frame),
            )
        )
        decay_sec = _estimate_decay_seconds(y, sr, refined_time)

        candidates.append(
            OnsetCandidate(
                time_seconds=round(refined_time, 5),
                strength=round(strength, 4),
                peak_amplitude=round(peak_amp, 4),
                spectral_centroid_hz=round(centroid, 1),
                low_energy_ratio=round(low_e, 4),
                mid_energy_ratio=round(mid_e, 4),
                high_energy_ratio=round(high_e, 4),
                decay_seconds=decay_sec,
            )
        )

    return candidates
