"""NABIZ API (FastAPI). Çalıştırma: uvicorn nabiz.api.main:app --app-dir src
Dokümantasyon: http://localhost:8000/docs
"""
from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from nabiz import config
from nabiz.api.routes import fleet, scenarios


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Senaryo karşılaştırmasının baz koşusu açılışta arka planda hazırlanır (süreç havuzunu da ısıtır); ilk kullanıcı beklemez
    threading.Thread(target=scenarios.baseline_runs, daemon=True).start()
    yield
    if scenarios.pool() is not None:
        scenarios.pool().shutdown(cancel_futures=True)


app = FastAPI(
    lifespan=lifespan,
    title="NABIZ – Fleet Health & Readiness API",
    version="0.4.0",
    description="Decision support for a **simulated** fleet. Predictions are out-of-fold; ground truth is never "
                "returned. Readiness counts engine-related causes only.",
)
app.add_middleware(CORSMiddleware, allow_origins=config.load("api")["cors"]["origins"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])
app.include_router(fleet.router)
app.include_router(scenarios.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}


@app.get("/meta", tags=["meta"])
def meta() -> dict:
    """Arayüzün ihtiyaç duyduğu sabitler: ufuk, eşikler, etiketler."""
    kpi = config.load("kpi")
    return {"horizon_days": config.load("simulation")["run"]["horizon_days"],
            "risk_thresholds_days": kpi["risk"], "rul_lower_quantile": kpi["prediction"]["rul_lower_quantile"],
            "bases": [{"id": b["id"], "name": b["name"]} for b in config.load("fleet")["bases"]],
            "labels": {"data": "Simulated fleet; engine data from NASA N-CMAPSS (simulated commercial turbofan).",
                       "readiness": "Engine-related readiness only.", "cost": "Relative cost units."}}
