"""NABIZ API (FastAPI). Çalıştırma: uvicorn nabiz.api.main:app --app-dir src
Dokümantasyon: http://localhost:8000/docs
"""
from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from nabiz import config
from nabiz.api.routes import assistant, fleet, manager, scenarios, workorders
from nabiz.errors import NabizError


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Senaryo karşılaştırmasının baz koşusu açılışta arka planda hazırlanır (süreç havuzunu da ısıtır); ilk kullanıcı beklemez
    threading.Thread(target=lambda: (scenarios.baseline_runs(), scenarios.baseline_series()), daemon=True).start()
    yield
    if scenarios.pool() is not None:
        scenarios.pool().shutdown(cancel_futures=True)


app = FastAPI(
    lifespan=lifespan,
    title="NABIZ – Fleet Health & Readiness API",
    version="1.4.0",
    description="Decision support for a **simulated** fleet. Predictions are out-of-fold; ground truth is never "
                "returned. Readiness counts engine-related causes only.",
)
app.add_middleware(CORSMiddleware, allow_origins=config.load("api")["cors"]["origins"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])
# Hata yanıtları: İngilizce "detail" + arayüzün çevirdiği "code" ve "params" (D-063)
@app.exception_handler(NabizError)
async def nabiz_error(_: Request, e: NabizError) -> JSONResponse:
    return JSONResponse(e.body(), status_code=e.status)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, e: RequestValidationError) -> JSONResponse:
    errs = e.errors()
    field = ".".join(str(p) for p in errs[0]["loc"][1:]) if errs else "request"
    body = NabizError("request.invalid", field=field).body()
    return JSONResponse({**body, "errors": jsonable(errs)}, status_code=422)


@app.exception_handler(Exception)
async def server_error(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse(NabizError("server.error").body(), status_code=500)


def jsonable(errs: list[dict]) -> list[dict]:
    # pydantic hatalarında JSON'a çevrilemeyen nesneler (ör. ctx içindeki istisna) metne çevrilir
    return [{k: (v if k != "ctx" else {ck: str(cv) for ck, cv in v.items()}) for k, v in x.items() if k != "url"}
            for x in errs]


app.include_router(fleet.router)
app.include_router(scenarios.router)
app.include_router(workorders.router)
app.include_router(manager.router)
app.include_router(assistant.router)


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
