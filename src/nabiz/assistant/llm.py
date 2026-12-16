"""OpenAI uyumlu sohbet istemcisi (httpx; ek paket yok). Groq ve yerel Ollama aynı kodla çalışır.
Ayarlar .env'den: NABIZ_LLM_BASE_URL, NABIZ_LLM_MODEL, anahtar NABIZ_LLM_API_KEY veya GROQ_API_KEY.
Anahtar sadece sunucuda kullanılır; yanıtlara ve loglara yazılmaz."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

import httpx

from nabiz import config
from nabiz.errors import NabizError

# Ölçüm betiği bunu ayarlayabilir (config'deki rate_limit_wait_s yerine)
RATE_LIMIT_WAIT_S: int | None = None
WAITED_S = 0.0                  # toplam bekleme (ölçümde gecikmeden düşülür)
KEYS = ("NABIZ_LLM_BASE_URL", "NABIZ_LLM_MODEL", "NABIZ_LLM_API_KEY", "GROQ_API_KEY")


@dataclass(frozen=True)
class Settings:
    base_url: str
    model: str
    api_key: str

    @property
    def local(self) -> bool:
        return any(h in self.base_url for h in ("localhost", "127.0.0.1", "host.docker.internal"))

    @property
    def configured(self) -> bool:
        # yerel sunucu anahtar istemez
        return bool(self.model) and (bool(self.api_key) or self.local)

    @property
    def provider(self) -> str:
        return "local" if self.local else ("groq" if "groq.com" in self.base_url else "remote")


def settings() -> Settings:
    vals: dict[str, str] = {}
    f = config.path(".env")
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() in KEYS:
                    vals[k.strip()] = v.strip()
    vals.update({k: os.environ[k] for k in KEYS if os.environ.get(k)})      # ortam değişkeni önceliklidir
    cfg = config.load("api")["assistant"]
    return Settings(base_url=(vals.get("NABIZ_LLM_BASE_URL") or cfg["default_base_url"]).rstrip("/"),
                    model=vals.get("NABIZ_LLM_MODEL") or cfg["default_model"],
                    api_key=vals.get("NABIZ_LLM_API_KEY") or vals.get("GROQ_API_KEY") or "")


def chat(messages: list[dict], tools: list[dict] | None, s: Settings | None = None) -> dict:
    """Tek tur: modelin mesajını döndürür ({"content", "tool_calls"?}). Hatalar kodlu NabizError olur."""
    s = s or settings()
    if not s.configured:
        raise NabizError("assistant.not_configured", status=503)
    cfg = config.load("api")["assistant"]
    body = {"model": s.model, "messages": messages, "temperature": cfg["temperature"], "max_tokens": cfg["max_tokens"]}
    if tools:
        body["tools"], body["tool_choice"] = tools, "auto"
    headers = {"Authorization": f"Bearer {s.api_key}"} if s.api_key else {}
    retried_tool_call, waits = False, 0
    while True:
        try:
            r = httpx.post(f"{s.base_url}/chat/completions", json=body, headers=headers, timeout=cfg["timeout_s"])
        except httpx.TimeoutException:
            raise NabizError("assistant.timeout", status=504, seconds=cfg["timeout_s"]) from None
        except httpx.HTTPError:
            raise NabizError("assistant.unreachable", status=502, provider=s.provider) from None
        # Model bazen bozuk bir araç çağrısı üretir (Groq: 400 tool_use_failed); bir kez tekrar denenir
        if r.status_code == 400 and not retried_tool_call and _tool_use_failed(r):
            retried_tool_call = True
            continue
        # Dakikalık token sınırı: rate_limit_wait_s > 0 ise (ölçüm betiği) kısa beklemeler sunucuda beklenir
        wait = _seconds(r.headers.get("retry-after") or "60") if r.status_code == 429 else 0
        limit = cfg["rate_limit_wait_s"] if RATE_LIMIT_WAIT_S is None else RATE_LIMIT_WAIT_S
        if 0 < wait <= limit and waits < 5:
            global WAITED_S
            waits += 1
            WAITED_S += wait + 1
            time.sleep(wait + 1)
            continue
        break
    if r.status_code == 429:
        wait = r.headers.get("retry-after") or "60"
        raise NabizError("assistant.rate_limited", status=429, seconds=_seconds(wait))
    if r.status_code in (401, 403):
        raise NabizError("assistant.auth", status=502)
    if r.status_code >= 400:
        raise NabizError("assistant.provider_error", status=502, status_code=r.status_code)
    return r.json()["choices"][0]["message"]


def _tool_use_failed(r: httpx.Response) -> bool:
    try:
        return (r.json().get("error") or {}).get("code") == "tool_use_failed"
    except ValueError:
        return False


def _seconds(v: str) -> int:
    try:
        return max(1, round(float(v)))
    except ValueError:
        return 60
