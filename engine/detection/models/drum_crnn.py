"""PyTorch Multi-Label Convolutional Recurrent Neural Network (DrumCRNN) for drum transcription."""

from __future__ import annotations

import librosa
import numpy as np
import torch
import torch.nn as nn

from engine.types import ALL_DRUM_CLASSES

FEATURE_SR = 44100
FEATURE_HOP_LENGTH = 256  # ~5.805 ms per frame
FEATURE_N_FFT = 2048
FEATURE_N_MELS = 80


def extract_drum_features(audio_mono: np.ndarray, sample_rate: int = FEATURE_SR) -> np.ndarray:
    """Compute 2-channel (log-Mel, positive spectral flux) tensor of shape (2, 80, T)."""
    if sample_rate != FEATURE_SR:
        y = librosa.resample(audio_mono.astype(np.float32), orig_sr=sample_rate, target_sr=FEATURE_SR)
    else:
        y = audio_mono.astype(np.float32, copy=False)

    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 1e-6:
        y = y / peak

    mel = librosa.feature.melspectrogram(
        y=y,
        sr=FEATURE_SR,
        n_fft=FEATURE_N_FFT,
        hop_length=FEATURE_HOP_LENGTH,
        n_mels=FEATURE_N_MELS,
        fmin=25.0,
        fmax=16000.0,
        power=1.0,
    )
    log_mel = np.log1p(20.0 * mel).astype(np.float32)
    # Normalise per-song mean/std gently without erasing relative band balance
    mean = float(np.mean(log_mel))
    std = float(np.std(log_mel)) + 1e-6
    norm_mel = ((log_mel - mean) / std).astype(np.float32)

    flux = np.maximum(0.0, np.diff(log_mel, axis=1, prepend=log_mel[:, :1])).astype(np.float32)
    flux_scale = float(np.percentile(flux, 99.0)) + 1e-6 if flux.size else 1.0
    norm_flux = np.clip(flux / flux_scale, 0.0, 3.0).astype(np.float32)

    return np.stack([norm_mel, norm_flux], axis=0)


class _ConvBlock(nn.Module):
    def __init__(self, in_ch: int, out_ch: int, freq_pool: int = 2) -> None:
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, kernel_size=(3, 3), padding=(1, 1), bias=False),
            nn.BatchNorm2d(out_ch),
            nn.GELU(),
            nn.Conv2d(out_ch, out_ch, kernel_size=(3, 3), padding=(1, 1), bias=False),
            nn.BatchNorm2d(out_ch),
            nn.GELU(),
            nn.MaxPool2d(kernel_size=(freq_pool, 1)),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class DrumCRNN(nn.Module):
    """Frame-synchronous multi-label CRNN predicting 13 drum onset probabilities & velocities."""

    def __init__(self, num_classes: int = len(ALL_DRUM_CLASSES), hidden_size: int = 128) -> None:
        super().__init__()
        self.num_classes = num_classes
        self.conv1 = _ConvBlock(2, 32, freq_pool=2)   # 80 -> 40
        self.conv2 = _ConvBlock(32, 64, freq_pool=2)  # 40 -> 20
        self.conv3 = _ConvBlock(64, 96, freq_pool=2)  # 20 -> 10

        self.proj = nn.Sequential(
            nn.Linear(96 * 10, 192),
            nn.LayerNorm(192),
            nn.GELU(),
            nn.Dropout(0.15),
        )
        self.gru = nn.GRU(
            input_size=192,
            hidden_size=hidden_size,
            num_layers=2,
            batch_first=True,
            bidirectional=True,
            dropout=0.15,
        )
        self.onset_head = nn.Linear(hidden_size * 2, num_classes)
        self.velocity_head = nn.Linear(hidden_size * 2, num_classes)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """Forward pass.

        Args:
            x: Feature tensor of shape (B, 2, 80, T).

        Returns:
            onset_logits: (B, T, num_classes)
            velocity_pred: (B, T, num_classes) in [0, 1]
        """
        h = self.conv1(x)
        h = self.conv2(h)
        h = self.conv3(h)
        # (B, C, F, T) -> (B, T, C*F)
        b, c, f, t = h.shape
        h = h.permute(0, 3, 1, 2).reshape(b, t, c * f)
        h = self.proj(h)
        h, _ = self.gru(h)
        onset_logits = self.onset_head(h)
        velocity_pred = torch.sigmoid(self.velocity_head(h))
        return onset_logits, velocity_pred

    @torch.no_grad()
    def predict_chunked(
        self,
        features: np.ndarray,
        device: str | torch.device = "cpu",
        chunk_frames: int = 2048,
        overlap_frames: int = 128,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Run inference over arbitrarily long spectrograms using overlap-add blending.

        Returns:
            probs: (T, num_classes) float32 probabilities in [0, 1]
            vels: (T, num_classes) float32 normalized velocities in [0, 1]
        """
        self.eval()
        total_frames = features.shape[2]
        if total_frames == 0:
            return (
                np.zeros((0, self.num_classes), dtype=np.float32),
                np.zeros((0, self.num_classes), dtype=np.float32),
            )

        if total_frames <= chunk_frames:
            x = torch.from_numpy(features).unsqueeze(0).to(device)
            logits, vel = self.forward(x)
            probs = torch.sigmoid(logits).squeeze(0).cpu().numpy().astype(np.float32)
            vels = vel.squeeze(0).cpu().numpy().astype(np.float32)
            return probs, vels

        probs_acc = np.zeros((total_frames, self.num_classes), dtype=np.float32)
        vels_acc = np.zeros((total_frames, self.num_classes), dtype=np.float32)
        weight_acc = np.zeros((total_frames, 1), dtype=np.float32)

        step = max(1, chunk_frames - overlap_frames)
        for start in range(0, total_frames, step):
            end = min(total_frames, start + chunk_frames)
            chunk = features[:, :, start:end]
            x = torch.from_numpy(chunk).unsqueeze(0).to(device)
            logits, vel = self.forward(x)
            c_prob = torch.sigmoid(logits).squeeze(0).cpu().numpy().astype(np.float32)
            c_vel = vel.squeeze(0).cpu().numpy().astype(np.float32)

            length = end - start
            w = np.ones((length, 1), dtype=np.float32)
            fade = min(overlap_frames // 2, length // 4)
            if fade > 0:
                ramp = np.linspace(0.1, 1.0, fade, dtype=np.float32)[:, None]
                if start > 0:
                    w[:fade] = ramp
                if end < total_frames:
                    w[-fade:] = ramp[::-1]

            probs_acc[start:end] += c_prob * w
            vels_acc[start:end] += c_vel * w
            weight_acc[start:end] += w
            if end == total_frames:
                break

        weight_acc = np.maximum(weight_acc, 1e-6)
        return probs_acc / weight_acc, vels_acc / weight_acc

