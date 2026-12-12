"""LSTM karşılaştırma modeli (sadece karşılaştırma amaçlı): son N uçuşun özet dizisinden RUL tahmini."""
from __future__ import annotations

import numpy as np
import pandas as pd
import torch
from torch import nn


def make_windows(df: pd.DataFrame, feats: list[str], window: int, mean: np.ndarray, std: np.ndarray):
    """Her uçuş için o uçuşla biten (geçmişe bakan) pencere; erken uçuşlar başta sıfırla doldurulur."""
    xs, ys, idx = [], [], []
    for _, g in df.sort_values(["engine_id", "cycle"]).groupby("engine_id", sort=False):
        a = ((g[feats].to_numpy(dtype=np.float32) - mean) / std)
        a = np.nan_to_num(a)
        pad = np.zeros((window - 1, a.shape[1]), dtype=np.float32)
        a = np.vstack([pad, a])
        for t in range(len(g)):
            xs.append(a[t:t + window])
        ys.append(g["rul"].to_numpy(dtype=np.float32))
        idx.extend(g.index)
    return np.stack(xs), np.concatenate(ys), np.array(idx)


class RulLSTM(nn.Module):
    def __init__(self, n_in: int, hidden: int = 64):
        super().__init__()
        self.lstm = nn.LSTM(n_in, hidden, num_layers=2, batch_first=True, dropout=0.2)
        self.head = nn.Sequential(nn.Linear(hidden, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(out[:, -1]).squeeze(-1)


def fit_predict(train: pd.DataFrame, test: pd.DataFrame, feats: list[str], window: int = 20,
                epochs: int = 40, seed: int = 42) -> pd.Series:
    torch.manual_seed(seed)
    np.random.seed(seed)
    mean = train[feats].mean().to_numpy(dtype=np.float32)
    std = train[feats].std().replace(0, 1).fillna(1).to_numpy(dtype=np.float32)
    xtr, ytr, _ = make_windows(train, feats, window, mean, std)
    xte, _, ite = make_windows(test, feats, window, mean, std)
    model = RulLSTM(len(feats))
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.MSELoss()
    xtr_t, ytr_t = torch.from_numpy(xtr), torch.from_numpy(ytr)
    gen = torch.Generator().manual_seed(seed)
    model.train()
    for _ in range(epochs):
        perm = torch.randperm(len(xtr_t), generator=gen)
        for b in range(0, len(perm), 256):
            j = perm[b:b + 256]
            opt.zero_grad()
            loss = loss_fn(model(xtr_t[j]), ytr_t[j])
            loss.backward()
            opt.step()
    model.eval()
    with torch.no_grad():
        pred = model(torch.from_numpy(xte)).numpy()
    return pd.Series(np.clip(pred, 0, None), index=ite)
