"""Train DrumCRNN on diverse multi-genre drum + mixed-audio mixtures using PyTorch (CUDA/CPU)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engine.detection.models.drum_crnn import (
    FEATURE_HOP_LENGTH,
    FEATURE_SR,
    DrumCRNN,
    extract_drum_features,
)
from engine.evaluation.synthetic_dataset import GENRES, generate_synthetic_song
from engine.types import ALL_DRUM_CLASSES

_CLASS_IDX = {cls: i for i, cls in enumerate(ALL_DRUM_CLASSES)}


class SyntheticDrumDataset(Dataset):
    """Generates varied multi-genre drum + mix-bleed spectrogram excerpts with frame targets."""

    def __init__(self, num_samples: int = 240, base_seed: int = 1000) -> None:
        self.items: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        rng = np.random.default_rng(base_seed)

        for i in range(num_samples):
            genre = GENRES[i % len(GENRES)]
            bpm = float(rng.uniform(75.0, 175.0))
            swing = float(rng.uniform(0.0, 0.7)) if genre in ("jazz", "hiphop", "funk") else 0.0
            bleed = float(rng.uniform(0.0, 0.25))  # simulates residual Demucs/HPSS bleed
            song = generate_synthetic_song(
                genre=genre,
                bpm=bpm,
                num_bars=4,
                sample_rate=FEATURE_SR,
                seed=base_seed + i,
                swing_amount=swing,
                mix_interference_level=bleed,
                timing_jitter_sec=0.003,
            )
            # Blend mostly drums + subtle mix bleed for robustness to imperfect stem separation
            audio = np.mean(song.drums_stereo, axis=0) * 0.85 + np.mean(song.mix_stereo, axis=0) * 0.15
            feats = extract_drum_features(audio, sample_rate=FEATURE_SR)
            t_frames = feats.shape[2]
            target_frames = 1024  # ~5.9s fixed crop for batching
            if t_frames < target_frames:
                pad = target_frames - t_frames
                feats = np.pad(feats, ((0, 0), (0, 0), (0, pad)), mode="constant")
            else:
                feats = feats[:, :, :target_frames]

            onset_target = np.zeros((target_frames, len(ALL_DRUM_CLASSES)), dtype=np.float32)
            vel_target = np.zeros((target_frames, len(ALL_DRUM_CLASSES)), dtype=np.float32)

            for hit in song.ground_truth:
                f = int(round(hit.time_seconds * FEATURE_SR / FEATURE_HOP_LENGTH))
                c = _CLASS_IDX[hit.instrument]
                vel_n = hit.velocity / 127.0
                for offset, w in ((-1, 0.45), (0, 1.0), (1, 0.45)):
                    idx = f + offset
                    if 0 <= idx < target_frames:
                        onset_target[idx, c] = max(onset_target[idx, c], w)
                        vel_target[idx, c] = max(vel_target[idx, c], vel_n)

            self.items.append((feats, onset_target, vel_target))

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int):
        f, o, v = self.items[idx]
        return torch.from_numpy(f), torch.from_numpy(o), torch.from_numpy(v)


def train(epochs: int = 16, samples: int = 280, batch_size: int = 8, out_path: Path | None = None) -> Path:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Training DrumCRNN on device={device} with {samples} multi-genre mixtures for {epochs} epochs...")
    t0 = time.time()

    train_ds = SyntheticDrumDataset(num_samples=samples, base_seed=2026)
    val_ds = SyntheticDrumDataset(num_samples=max(28, samples // 6), base_seed=9090)
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)

    model = DrumCRNN(num_classes=len(ALL_DRUM_CLASSES)).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1.5e-3, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    # Positive class weighting handles sparse drum onset frames (~2-5% positive)
    pos_weight = torch.full((len(ALL_DRUM_CLASSES),), 10.0, device=device)
    bce = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    mse = nn.MSELoss(reduction="none")

    best_val_loss = float("inf")
    save_path = out_path or (PROJECT_ROOT / "models" / "weights" / "drum_crnn_v1.pt")
    save_path.parent.mkdir(parents=True, exist_ok=True)

    for epoch in range(1, epochs + 1):
        model.train()
        tr_loss = 0.0
        for x, y_onset, y_vel in train_loader:
            x, y_onset, y_vel = x.to(device), y_onset.to(device), y_vel.to(device)
            optimizer.zero_grad()
            logits, vel_pred = model(x)
            loss_onset = bce(logits, y_onset)
            mask = (y_onset > 0.5).float()
            loss_vel = (mse(vel_pred, y_vel) * mask).sum() / (mask.sum() + 1e-6)
            loss = loss_onset + 0.5 * loss_vel
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
            tr_loss += float(loss.item())
        scheduler.step()

        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for x, y_onset, y_vel in val_loader:
                x, y_onset, y_vel = x.to(device), y_onset.to(device), y_vel.to(device)
                logits, vel_pred = model(x)
                loss_onset = bce(logits, y_onset)
                mask = (y_onset > 0.5).float()
                loss_vel = (mse(vel_pred, y_vel) * mask).sum() / (mask.sum() + 1e-6)
                val_loss += float((loss_onset + 0.5 * loss_vel).item())

        tr_avg = tr_loss / max(1, len(train_loader))
        val_avg = val_loss / max(1, len(val_loader))
        print(f"Epoch {epoch:02d}/{epochs} | train_loss={tr_avg:.4f} | val_loss={val_avg:.4f}")
        if val_avg < best_val_loss:
            best_val_loss = val_avg
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "classes": [c.value for c in ALL_DRUM_CLASSES],
                    "val_loss": best_val_loss,
                },
                str(save_path),
            )

    print(f"Training complete in {time.time() - t0:.1f}s. Best val_loss={best_val_loss:.4f} -> {save_path}")
    return save_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train DrumCRNN multi-label drum classifier.")
    parser.add_argument("--epochs", type=int, default=16)
    parser.add_argument("--samples", type=int, default=280)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    train(epochs=args.epochs, samples=args.samples, batch_size=args.batch_size, out_path=args.out)

