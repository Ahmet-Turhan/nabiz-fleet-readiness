"""NABIZ Asistan uç noktaları (Faz 8). Anahtar sunucuda kalır; yanıtta yalnızca sağlayıcı türü ve model adı döner."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from nabiz.assistant import llm, service

router = APIRouter(tags=["assistant"])


class Turn(BaseModel):
    question: str = Field(..., max_length=2000)
    answer: str = Field(..., max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(..., description="Question in English or Turkish")
    lang: Literal["en", "tr"] = "en"
    day: int = Field(0, ge=0, description="Simulation day shown in the UI")
    history: list[Turn] = Field(default_factory=list, description="Last question-answer pairs (not stored)")


@router.get("/assistant/status")
def status() -> dict:
    s = llm.settings()
    return {"configured": s.configured, "provider": s.provider, "model": s.model if s.configured else None,
            "data_leaves_computer": s.configured and not s.local}


@router.post("/assistant/ask")
def ask(req: AskRequest) -> dict:
    """Soruyu salt-okur araçlarla cevaplar; cevaptaki sayılar araç çıktılarıyla doğrulanır. Hiçbir şey kaydedilmez."""
    return service.ask(req.question, req.lang, req.day, [t.model_dump() for t in req.history])
