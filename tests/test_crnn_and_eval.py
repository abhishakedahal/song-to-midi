"""Unit tests for DrumCRNN forward/chunked inference and evaluation metrics."""

from __future__ import annotations

import numpy as np
import torch

from engine.detection.models.drum_crnn import DrumCRNN, extract_drum_features
from engine.evaluation.metrics import evaluate_transcription
from engine.evaluation.synthetic_dataset import GroundTruthHit
from engine.types import ALL_DRUM_CLASSES, DrumClass, DrumHit


def test_drum_crnn_shape_and_chunked_consistency():
    model = DrumCRNN(num_classes=len(ALL_DRUM_CLASSES))
    model.eval()
    sr = 44100
    audio = np.random.default_rng(42).normal(0, 0.2, sr * 2).astype(np.float32)
    feats = extract_drum_features(audio, sample_rate=sr)
    assert feats.shape[0] == 2
    assert feats.shape[1] == 80

    probs, vels = model.predict_chunked(feats, device="cpu", chunk_frames=180, overlap_frames=32)
    assert probs.shape == (feats.shape[2], len(ALL_DRUM_CLASSES))
    assert vels.shape == (feats.shape[2], len(ALL_DRUM_CLASSES))
    assert float(probs.min()) >= 0.0 and float(probs.max()) <= 1.0


def test_evaluation_metrics_exact_and_partial_match():
    gt = [
        GroundTruthHit(instrument=DrumClass.KICK, time_seconds=0.0, velocity=110),
        GroundTruthHit(instrument=DrumClass.CLOSED_HIHAT, time_seconds=0.0, velocity=80),
        GroundTruthHit(instrument=DrumClass.SNARE, time_seconds=0.5, velocity=105),
    ]
    pred = [
        DrumHit(id="1", instrument=DrumClass.KICK, time_seconds=0.005, quantized_time_seconds=0.0, confidence=0.95, velocity=112),
        DrumHit(id="2", instrument=DrumClass.CLOSED_HIHAT, time_seconds=0.008, quantized_time_seconds=0.0, confidence=0.88, velocity=78),
        DrumHit(id="3", instrument=DrumClass.SNARE, time_seconds=0.495, quantized_time_seconds=0.5, confidence=0.92, velocity=102),
    ]
    report = evaluate_transcription(gt, pred, gt_bpm=120.0, pred_bpm=120.0)
    assert report.event_f1 == 1.0
    assert report.labeled_f1 == 1.0
    assert report.classification_accuracy_on_matched_onsets == 1.0
    assert report.quantized_event_accuracy == 1.0
    assert report.onset_mae_ms < 10.0

