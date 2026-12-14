"""PyTorch neural models for multi-label drum onset and instrument transcription."""

from engine.detection.models.drum_crnn import DrumCRNN, extract_drum_features

__all__ = ["DrumCRNN", "extract_drum_features"]

