"""Section 11: Evaluation metrics for drum onset detection, classification, timing, and MIDI quality."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from engine.evaluation.synthetic_dataset import GroundTruthHit
from engine.types import ALL_DRUM_CLASSES, DrumClass, DrumHit


@dataclass(slots=True)
class ClassMetrics:
    instrument: str
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1: float


@dataclass(slots=True)
class EvaluationReport:
    event_precision: float
    event_recall: float
    event_f1: float
    labeled_precision: float
    labeled_recall: float
    labeled_f1: float
    classification_accuracy_on_matched_onsets: float
    onset_mae_ms: float
    onset_median_ae_ms: float
    quantized_event_accuracy: float
    velocity_correlation: float
    note_count_ratio: float
    bpm_error_abs: float
    per_class: list[ClassMetrics] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _match_timestamps(
    gt_times: list[float],
    pred_times: list[float],
    tolerance_sec: float,
) -> list[tuple[int, int, float]]:
    """Greedy closest-pair 1-to-1 matching within tolerance_sec."""
    pairs: list[tuple[float, int, int]] = []
    for gi, gt in enumerate(gt_times):
        for pi, pt in enumerate(pred_times):
            diff = abs(pt - gt)
            if diff <= tolerance_sec:
                pairs.append((diff, gi, pi))
    pairs.sort(key=lambda x: x[0])

    used_gt: set[int] = set()
    used_pred: set[int] = set()
    matches: list[tuple[int, int, float]] = []
    for diff, gi, pi in pairs:
        if gi not in used_gt and pi not in used_pred:
            used_gt.add(gi)
            used_pred.add(pi)
            matches.append((gi, pi, diff))
    return matches


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return round(prec, 4), round(rec, 4), round(f1, 4)


def evaluate_transcription(
    ground_truth: list[GroundTruthHit],
    predicted: list[DrumHit],
    gt_bpm: float,
    pred_bpm: float,
    onset_tolerance_sec: float = 0.050,
) -> EvaluationReport:
    """Evaluate predicted DrumHits against GroundTruthHits across onset, class, timing, and MIDI metrics."""
    gt_times = [g.time_seconds for g in ground_truth]
    pred_raw_times = [p.time_seconds for p in predicted]
    pred_q_times = [p.effective_time() for p in predicted]

    # 1. Class-agnostic onset matching (unique timestamp clustering or 1-to-1)
    # Collapse simultaneous GT timestamps within 10ms for pure onset evaluation
    def _unique_times(times: list[float], min_gap: float = 0.015) -> list[float]:
        if not times:
            return []
        st = sorted(times)
        out = [st[0]]
        for t in st[1:]:
            if t - out[-1] > min_gap:
                out.append(t)
        return out

    u_gt = _unique_times(gt_times)
    u_pred = _unique_times(pred_raw_times)
    onset_matches = _match_timestamps(u_gt, u_pred, onset_tolerance_sec)
    ev_tp = len(onset_matches)
    ev_fp = len(u_pred) - ev_tp
    ev_fn = len(u_gt) - ev_tp
    ev_prec, ev_rec, ev_f1 = _prf(ev_tp, ev_fp, ev_fn)

    # 2. Labeled per-class 1-to-1 matching
    total_tp = 0
    total_fp = 0
    total_fn = 0
    per_class: list[ClassMetrics] = []
    matched_diffs_ms: list[float] = []
    matched_gt_vels: list[int] = []
    matched_pred_vels: list[int] = []

    for cls in ALL_DRUM_CLASSES:
        gt_cls = [g for g in ground_truth if g.instrument == cls]
        pred_cls = [p for p in predicted if p.instrument == cls]
        m = _match_timestamps(
            [g.time_seconds for g in gt_cls],
            [p.time_seconds for p in pred_cls],
            onset_tolerance_sec,
        )
        tp = len(m)
        fp = len(pred_cls) - tp
        fn = len(gt_cls) - tp
        total_tp += tp
        total_fp += fp
        total_fn += fn
        for gi, pi, diff in m:
            matched_diffs_ms.append(diff * 1000.0)
            matched_gt_vels.append(gt_cls[gi].velocity)
            matched_pred_vels.append(pred_cls[pi].velocity)

        if gt_cls or pred_cls:
            p_c, r_c, f_c = _prf(tp, fp, fn)
            per_class.append(
                ClassMetrics(
                    instrument=cls.value,
                    tp=tp,
                    fp=fp,
                    fn=fn,
                    precision=p_c,
                    recall=r_c,
                    f1=f_c,
                )
            )

    lab_prec, lab_rec, lab_f1 = _prf(total_tp, total_fp, total_fn)

    # Classification accuracy on matched onsets (any-class match within tolerance)
    raw_matches = _match_timestamps(gt_times, pred_raw_times, onset_tolerance_sec)
    class_acc = (
        sum(1 for gi, pi, _ in raw_matches if ground_truth[gi].instrument == predicted[pi].instrument)
        / len(raw_matches)
        if raw_matches
        else 0.0
    )

    # Quantised alignment accuracy
    q_correct = 0
    for cls in ALL_DRUM_CLASSES:
        gt_cls = [g for g in ground_truth if g.instrument == cls]
        pred_cls = [p for p in predicted if p.instrument == cls]
        qm = _match_timestamps(
            [g.time_seconds for g in gt_cls],
            [p.effective_time() for p in pred_cls],
            max(onset_tolerance_sec, 0.065),
        )
        q_correct += len(qm)
    quant_acc = q_correct / len(ground_truth) if ground_truth else 0.0

    # Velocity correlation
    if len(matched_gt_vels) >= 3 and np.std(matched_gt_vels) > 1e-5 and np.std(matched_pred_vels) > 1e-5:
        vel_corr = float(np.corrcoef(matched_gt_vels, matched_pred_vels)[0, 1])
    else:
        vel_corr = 0.0

    mae_ms = float(np.mean(matched_diffs_ms)) if matched_diffs_ms else 0.0
    med_ms = float(np.median(matched_diffs_ms)) if matched_diffs_ms else 0.0
    ratio = len(predicted) / max(1, len(ground_truth))

    return EvaluationReport(
        event_precision=ev_prec,
        event_recall=ev_rec,
        event_f1=ev_f1,
        labeled_precision=lab_prec,
        labeled_recall=lab_rec,
        labeled_f1=lab_f1,
        classification_accuracy_on_matched_onsets=round(float(class_acc), 4),
        onset_mae_ms=round(mae_ms, 2),
        onset_median_ae_ms=round(med_ms, 2),
        quantized_event_accuracy=round(float(quant_acc), 4),
        velocity_correlation=round(float(vel_corr), 4),
        note_count_ratio=round(float(ratio), 4),
        bpm_error_abs=round(abs(pred_bpm - gt_bpm), 2),
        per_class=per_class,
    )

