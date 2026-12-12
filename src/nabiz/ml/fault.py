"""Arıza modu sınıflandırıcısı: sensör kalıntılarından hangi modül(ler)in bozulduğunu tahmin eder.

Veri setindeki etiket sadece eğitim ve ölçüm için kullanılır. Tahmin her uçuş için yapılır;
bozulma başlamadan önce sinyal yoktur, bu yüzden başarı "bozulma başlangıcından sonraki uçuş" ile raporlanır.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.preprocessing import LabelEncoder
from xgboost import XGBClassifier


def fit_classifier(X: pd.DataFrame, y: pd.Series, seed: int) -> tuple[XGBClassifier, LabelEncoder]:
    enc = LabelEncoder().fit(y)
    m = XGBClassifier(n_estimators=400, learning_rate=0.05, max_depth=5, subsample=0.8,
                      colsample_bytree=0.7, random_state=seed, n_jobs=-1, eval_metric="mlogloss")
    m.fit(X, enc.transform(y))
    return m, enc


def predict_proba(m: XGBClassifier, enc: LabelEncoder, X: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(m.predict_proba(X), columns=[f"p_{c}" for c in enc.classes_], index=X.index)


def evaluate(y_true: pd.Series, proba: pd.DataFrame) -> dict:
    classes = [c[2:] for c in proba.columns]
    pred = np.array(classes)[proba.to_numpy().argmax(axis=1)]
    return {
        "macro_f1": float(f1_score(y_true, pred, average="macro")),
        "accuracy": float(np.mean(pred == y_true.to_numpy())),
        "labels": classes,
        "confusion": confusion_matrix(y_true, pred, labels=classes).tolist(),
    }
