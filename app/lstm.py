"""LSTM autoencoder: learns normal behaviour, flags what it cannot reconstruct."""
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn

from app.detector import group
from app.simulate import simulate

WINDOW = 30
MODEL = Path("model.pt")

class Autoencoder(nn.Module):
    def __init__(self, features: int = 4, hidden: int = 16, latent: int = 3):
        super().__init__()
        self.encoder = nn.LSTM(features, hidden, batch_first=True)
        self.squeeze = nn.Linear(hidden, latent)
        self.decoder = nn.LSTM(latent, hidden, batch_first=True)
        self.out = nn.Linear(hidden, features)

    def forward(self, x):
        _, (h, _) = self.encoder(x)
        z = self.squeeze(h[-1]).unsqueeze(1).repeat(1, x.size(1), 1)
        return self.out(self.decoder(z)[0])

def windows(values: np.ndarray) -> torch.Tensor:
    return torch.tensor(np.stack([values[i : i + WINDOW] for i in range(len(values) - WINDOW + 1)]), dtype=torch.float32)

def errors(model, values: np.ndarray) -> np.ndarray:
    """Error of each window's last point, so no future data is used."""
    x = windows(values)
    with torch.no_grad():
        return (model(x)[:, -1] - x[:, -1]).abs().numpy()

def train(epochs: int = 30) -> None:
    torch.manual_seed(0)
    normal = [simulate(None, seed=s) for s in range(100, 108)]  # fault-free runs
    mean, std = pd.concat(normal).mean().values, pd.concat(normal).std().values
    scaled = [(d.values - mean) / std for d in normal]
    x = torch.cat([windows(v) for v in scaled[:6]])
    model = Autoencoder()
    opt = torch.optim.Adam(model.parameters(), lr=0.01)
    for epoch in range(epochs):
        total = 0.0
        for idx in torch.randperm(len(x)).split(64):
            loss = nn.functional.mse_loss(model(x[idx]), x[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        print(f"epoch {epoch + 1}/{epochs}  loss {total / len(x):.4f}")
    # Threshold from two runs the model never trained on
    held_out = np.concatenate([errors(model, v) for v in scaled[6:]])
    limit = np.quantile(held_out, 0.999, axis=0) * 1.2
    torch.save({"state": model.state_dict(), "mean": mean.tolist(), "std": std.tolist(), "limit": limit.tolist()}, MODEL)

def detect_lstm(df: pd.DataFrame) -> list[dict]:
    if not MODEL.exists():
        raise RuntimeError("No model yet. Run: python -m app.lstm")
    saved = torch.load(MODEL, weights_only=True)
    model = Autoencoder()
    model.load_state_dict(saved["state"])
    err = errors(model, (df.values - np.array(saved["mean"])) / np.array(saved["std"]))
    flags = pd.DataFrame(err > np.array(saved["limit"]), columns=df.columns, index=df.index[WINDOW - 1 :])
    return group(flags)

if __name__ == "__main__":
    train()
