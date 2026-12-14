"""Stage E: Modular multi-label drum instrument classification and velocity/duration estimation."""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np
import torch

from engine.config import PROJECT_ROOT, DetectionConfig
from engine.detection.models.drum_crnn import (
    FEATURE_HOP_LENGTH,
    FEATURE_SR,
    DrumCRNN,
    extract_drum_features,
)
from engine.types import ALL_DRUM_CLASSES, DrumClass, DrumHit, OnsetCandidate, SeparatedStems

logger = logging.getLogger(__name__)


def _estimate_duration_for_class(instrument: DrumClass, decay_seconds: float) -> float:
    if instrument in (DrumClass.CRASH, DrumClass.RIDE):
        return round(float(np.clip(max(0.45, decay_seconds), 0.35, 1.5)), 3)
    if instrument == DrumClass.OPEN_HIHAT:
        return round(float(np.clip(max(0.25, decay_seconds), 0.2, 0.9)), 3)
    if instrument in (DrumClass.LOW_TOM, DrumClass.MID_TOM, DrumClass.HIGH_TOM):
        return round(float(np.clip(decay_seconds, 0.14, 0.45)), 3)
    return round(float(np.clip(decay_seconds, 0.08, 0.22)), 3)


def _amplitude_to_midi_velocity(
    rel_amp: float,
    band_share: float = 1.0,
    gamma: float = 0.85,
    min_vel: int = 16,
    max_vel: int = 127,
) -> int:
    scaled = max(0.0, min(1.0, rel_amp * (0.55 + 0.45 * band_share)))
    curved = scaled ** gamma
    vel = int(round(min_vel + curved * (max_vel - min_vel)))
    return max(min_vel, min(max_vel, vel))


class DrumClassifierBackend(ABC):
    """Abstract interface for modular drum instrument classifiers."""

    @abstractmethod
    def classify(
        self,
        stems: SeparatedStems,
        candidates: list[OnsetCandidate],
        config: DetectionConfig,
    ) -> list[DrumHit]:
        """Classify detected drum onsets into multi-label DrumHit events."""


class SpectralAcousticClassifier(DrumClassifierBackend):
    """Multi-zone acoustic-spectral classifier supporting simultaneous overlapping drum hits.

    Used both as a zero-weight baseline and as a fallback when neural weights are not present.
    """

    def classify(
        self,
        stems: SeparatedStems,
        candidates: list[OnsetCandidate],
        config: DetectionConfig,
    ) -> list[DrumHit]:
        if not candidates:
            return []

        y = stems.drums_mono
        sr = stems.sample_rate
        hits: list[DrumHit] = []
        threshold = config.ghost_note_threshold if config.detect_ghost_notes else config.confidence_threshold

        for cand in candidates:
            s_idx = max(0, int(round(cand.time_seconds * sr)))
            e_idx = min(len(y), s_idx + int(0.055 * sr))
            seg = y[s_idx:e_idx]
            if seg.size < 32:
                continue

            win = seg * np.hanning(len(seg))
            spec = np.abs(np.fft.rfft(win)) ** 2
            freqs = np.fft.rfftfreq(len(seg), d=1.0 / sr)
            total_e = float(np.sum(spec)) + 1e-12

            def _band(lo: float, hi: float) -> float:
                m = (freqs >= lo) & (freqs < hi)
                return float(np.sum(spec[m])) / total_e if np.any(m) else 0.0

            b_sub = _band(25.0, 100.0)
            b_punch = _band(100.0, 190.0)
            b_lowmid = _band(190.0, 450.0)
            b_snare = _band(450.0, 1600.0)
            b_crack = _band(1600.0, 4200.0)
            b_hat = _band(4200.0, 10000.0)
            b_air = _band(10000.0, 16500.0)

            # Spectral flatness on mid/high spectrum distinguishes noisy snares/hats from tonal toms
            hi_spec = spec[freqs >= 250.0] + 1e-12
            geo_mean = float(np.exp(np.mean(np.log(hi_spec))))
            arith_mean = float(np.mean(hi_spec))
            flatness = geo_mean / arith_mean if arith_mean > 0 else 0.0

            # Attack crispness (first 8ms vs 8-45ms)
            atk_end = min(len(seg), max(16, int(0.008 * sr)))
            atk_rms = float(np.sqrt(np.mean(seg[:atk_end] ** 2))) + 1e-8
            body_rms = float(np.sqrt(np.mean(seg[atk_end:] ** 2))) + 1e-8 if len(seg) > atk_end else atk_rms
            attack_ratio = min(5.0, atk_rms / body_rms)

            emitted_any = False
            per_zone_scores: list[tuple[DrumClass, float, float]] = []

            # Zone 1: Low-frequency drums (Kick vs Low/Mid Tom)
            low_total = b_sub + b_punch + 0.45 * b_lowmid
            if low_total >= 0.18:
                if b_sub >= b_lowmid * 0.85:
                    kick_conf = float(np.clip(0.42 + 0.8 * b_sub + 0.3 * b_punch + 0.1 * cand.strength, 0.0, 0.96))
                    per_zone_scores.append((DrumClass.KICK, kick_conf, low_total))
                else:
                    tom_cls = DrumClass.LOW_TOM if b_punch > b_lowmid else DrumClass.MID_TOM
                    tom_conf = float(np.clip(0.35 + 0.7 * (b_punch + b_lowmid) * (1.0 - 0.5 * flatness), 0.0, 0.90))
                    per_zone_scores.append((tom_cls, tom_conf, low_total))

            # Zone 2: Mid-frequency drums (Snare vs Clap vs High Tom vs Perc)
            mid_total = b_lowmid + b_snare + b_crack
            if mid_total >= 0.22:
                if flatness < 0.09 and b_lowmid + b_snare > b_crack * 1.8 and cand.decay_seconds > 0.12:
                    mid_cls = DrumClass.HIGH_TOM if b_snare > b_lowmid else DrumClass.MID_TOM
                    mid_conf = float(np.clip(0.38 + 0.65 * (b_lowmid + b_snare), 0.0, 0.90))
                elif b_crack > b_snare * 1.15 and b_sub < 0.12 and flatness > 0.12:
                    mid_cls = DrumClass.CLAP if attack_ratio < 2.2 else DrumClass.SNARE
                    mid_conf = float(np.clip(0.40 + 0.65 * (b_crack + b_hat * 0.3), 0.0, 0.92))
                elif b_snare + b_crack >= 0.24:
                    mid_cls = DrumClass.SNARE
                    mid_conf = float(np.clip(0.40 + 0.55 * mid_total + 0.15 * cand.strength, 0.0, 0.95))
                else:
                    mid_cls = DrumClass.OTHER_PERCUSSION
                    mid_conf = float(np.clip(0.32 + 0.5 * mid_total, 0.0, 0.85))
                per_zone_scores.append((mid_cls, mid_conf, mid_total))

            # Zone 3: High-frequency cymbals & percussion (Closed/Open/Pedal Hat, Crash, Ride, Shaker)
            high_total = b_hat + b_air + 0.25 * b_crack
            if high_total >= 0.16:
                if cand.decay_seconds >= 0.42:
                    if b_crack + b_hat > 0.45 and cand.peak_amplitude > 0.42:
                        hi_cls = DrumClass.CRASH
                    elif b_crack > b_air * 1.4:
                        hi_cls = DrumClass.RIDE
                    else:
                        hi_cls = DrumClass.OPEN_HIHAT
                    hi_conf = float(np.clip(0.40 + 0.6 * high_total, 0.0, 0.94))
                elif cand.decay_seconds >= 0.21:
                    hi_cls = DrumClass.OPEN_HIHAT
                    hi_conf = float(np.clip(0.38 + 0.6 * high_total, 0.0, 0.92))
                elif attack_ratio < 1.35 and b_hat > 0.30 and cand.peak_amplitude < 0.45:
                    hi_cls = DrumClass.SHAKER
                    hi_conf = float(np.clip(0.34 + 0.55 * high_total, 0.0, 0.86))
                else:
                    hi_cls = DrumClass.CLOSED_HIHAT
                    hi_conf = float(np.clip(0.42 + 0.65 * high_total + 0.1 * cand.strength, 0.0, 0.95))
                per_zone_scores.append((hi_cls, hi_conf, high_total))

            # If multi_label is disabled, keep only the highest-confidence instrument
            if not config.multi_label and per_zone_scores:
                per_zone_scores = [max(per_zone_scores, key=lambda x: x[1])]

            for cls, conf, band_share in per_zone_scores:
                if conf < threshold:
                    continue
                vel = _amplitude_to_midi_velocity(cand.peak_amplitude, band_share)
                is_ghost = bool(vel < 42 or conf < config.confidence_threshold)
                if is_ghost and not config.detect_ghost_notes:
                    continue
                hits.append(
                    DrumHit(
                        id=uuid.uuid4().hex[:10],
                        instrument=cls,
                        time_seconds=cand.time_seconds,
                        confidence=round(conf, 3),
                        velocity=vel,
                        duration_seconds=_estimate_duration_for_class(cls, cand.decay_seconds),
                        is_ghost=is_ghost,
                        source_onset_strength=cand.strength,
                    )
                )
                emitted_any = True

            if not emitted_any and cand.strength >= 0.45:
                vel = _amplitude_to_midi_velocity(cand.peak_amplitude, 0.6)
                hits.append(
                    DrumHit(
                        id=uuid.uuid4().hex[:10],
                        instrument=DrumClass.OTHER_PERCUSSION,
                        time_seconds=cand.time_seconds,
                        confidence=round(float(cand.strength * 0.7), 3),
                        velocity=vel,
                        duration_seconds=0.12,
                        is_ghost=vel < 42,
                        source_onset_strength=cand.strength,
                    )
                )

        hits.sort(key=lambda h: (h.time_seconds, h.instrument.value))
        return hits


class CRNNDrumClassifier(DrumClassifierBackend):
    """PyTorch Multi-Label DrumCRNN inference backend."""

    def __init__(self, weights_path: str | Path, device: str = "auto") -> None:
        self.weights_path = Path(weights_path)
        if not self.weights_path.is_absolute():
            self.weights_path = PROJECT_ROOT / self.weights_path
        if device == "auto":
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = device
        self._model: DrumCRNN | None = None

    def is_available(self) -> bool:
        return self.weights_path.exists() and self.weights_path.is_file()

    def _load_model(self) -> DrumCRNN:
        if self._model is None:
            model = DrumCRNN(num_classes=len(ALL_DRUM_CLASSES))
            ckpt = torch.load(str(self.weights_path), map_location=self.device, weights_only=True)
            state_dict = ckpt["model_state_dict"] if isinstance(ckpt, dict) and "model_state_dict" in ckpt else ckpt
            model.load_state_dict(state_dict)
            model.to(self.device)
            model.eval()
            self._model = model
        return self._model

    def classify(
        self,
        stems: SeparatedStems,
        candidates: list[OnsetCandidate],
        config: DetectionConfig,
    ) -> list[DrumHit]:
        model = self._load_model()
        feats = extract_drum_features(stems.drums_mono, sample_rate=stems.sample_rate)
        probs, vels = model.predict_chunked(feats, device=self.device)
        if probs.shape[0] == 0:
            return []

        y = stems.drums_mono
        sr = stems.sample_rate
        global_peak = float(np.max(np.abs(y))) + 1e-8
        # Per-class refractory window (~52 ms) prevents double-triggering on drum tails
        min_sep_frames = max(9, int(round(max(config.min_inter_onset_sec, 0.052) * FEATURE_SR / FEATURE_HOP_LENGTH)))
        # Calibrate probability thresholds for pos_weight=10.0 BCE training operating point
        strong_thresh = float(np.clip(max(0.62, config.confidence_threshold + 0.34), 0.35, 0.95))
        ghost_thresh = float(np.clip(max(0.46, config.ghost_note_threshold + 0.28), 0.25, strong_thresh))
        base_thresh = ghost_thresh if config.detect_ghost_notes else strong_thresh

        candidate_times = np.array([c.time_seconds for c in candidates], dtype=np.float64)
        hits: list[DrumHit] = []

        for cls_idx, drum_cls in enumerate(ALL_DRUM_CLASSES):
            p = probs[:, cls_idx]
            v = vels[:, cls_idx]
            last_frame = -min_sep_frames - 1
            for f in range(1, len(p) - 1):
                if p[f] >= p[f - 1] and p[f] >= p[f + 1] and p[f] >= base_thresh:
                    if f - last_frame < min_sep_frames:
                        if hits and hits[-1].instrument == drum_cls and p[f] > hits[-1].confidence:
                            hits.pop()
                        else:
                            continue
                    last_frame = f
                    approx_t = float(f * FEATURE_HOP_LENGTH / FEATURE_SR)
                    decay_sec = 0.14
                    strength = float(p[f])
                    matched_onset = False

                    # Snap to nearest high-precision acoustic onset if within 22ms
                    if candidate_times.size > 0:
                        nearest_i = int(np.argmin(np.abs(candidate_times - approx_t)))
                        if abs(candidate_times[nearest_i] - approx_t) <= 0.022:
                            approx_t = float(candidates[nearest_i].time_seconds)
                            decay_sec = candidates[nearest_i].decay_seconds
                            strength = max(strength, candidates[nearest_i].strength)
                            matched_onset = True

                    # Blend predicted neural velocity with local physical RMS energy
                    s_idx = max(0, int(round(approx_t * sr)))
                    e_idx = min(len(y), s_idx + int(0.035 * sr))
                    local_peak = float(np.max(np.abs(y[s_idx:e_idx]))) / global_peak if e_idx > s_idx else 0.0
                    # Reject low-confidence bleed spikes lacking physical transient support
                    if float(p[f]) < strong_thresh and not matched_onset and local_peak < 0.045:
                        continue
                    if local_peak < 0.02:
                        continue

                    vel_norm = 0.65 * float(v[f]) + 0.35 * min(1.0, local_peak)
                    midi_vel = max(14, min(127, int(round(14 + vel_norm * 113))))
                    is_ghost = bool(midi_vel < 42 or float(p[f]) < strong_thresh)

                    if is_ghost and not config.detect_ghost_notes:
                        continue

                    hits.append(
                        DrumHit(
                            id=uuid.uuid4().hex[:10],
                            instrument=drum_cls,
                            time_seconds=round(approx_t, 5),
                            confidence=round(float(p[f]), 3),
                            velocity=midi_vel,
                            duration_seconds=_estimate_duration_for_class(drum_cls, decay_sec),
                            is_ghost=is_ghost,
                            source_onset_strength=round(strength, 3),
                        )
                    )

        hits.sort(key=lambda h: (h.time_seconds, h.instrument.value))
        return hits


class HybridDrumClassifier(DrumClassifierBackend):
    """Uses trained DrumCRNN when available, falling back to SpectralAcousticClassifier."""

    def __init__(self, weights_path: str | Path) -> None:
        self.crnn = CRNNDrumClassifier(weights_path=weights_path)
        self.spectral = SpectralAcousticClassifier()

    def classify(
        self,
        stems: SeparatedStems,
        candidates: list[OnsetCandidate],
        config: DetectionConfig,
    ) -> list[DrumHit]:
        if self.crnn.is_available():
            try:
                return self.crnn.classify(stems, candidates, config)
            except Exception as exc:
                logger.warning("CRNN classification failed (%s); falling back to spectral classifier.", exc)
        return self.spectral.classify(stems, candidates, config)


def get_classifier(config: DetectionConfig | None = None) -> DrumClassifierBackend:
    """Factory returning the configured modular drum classifier backend."""
    cfg = config or DetectionConfig()
    if cfg.backend == "spectral":
        return SpectralAcousticClassifier()
    if cfg.backend == "crnn":
        crnn = CRNNDrumClassifier(cfg.crnn_weights_path)
        if not crnn.is_available():
            raise FileNotFoundError(
                f"CRNN weights not found at '{crnn.weights_path}'. Run scripts/train_drum_crnn.py or use backend='hybrid'."
            )
        return crnn
    return HybridDrumClassifier(cfg.crnn_weights_path)

