"""Kullanıcıya dönebilecek hatalar: sabit kod + parametre + İngilizce metin (D-063).
API yanıtı {"detail": metin, "code": kod, "params": {...}}; arayüz metni koddan kendi dilinde kurar.
Her kodun arayüz çevirisi frontend/src/i18n/messages.ts içinde "err.<kod>" anahtarıyla bulunur (testle denetlenir).
"""
from __future__ import annotations

MESSAGES = {
    "engine.unknown": "unknown engine: {engine}",
    "scenario.not_found": "scenario not found",
    "scenario.reports_missing": "report scenarios not loaded (scripts/load_simulation.py)",
    "analysis.no_results": "no results for this lead_time_factor (available: {available})",
    "scenario.service_level_range": "kit_service_level must be between 0 and 1",
    "scenario.unknown_base": "unknown base: {base}",
    "scenario.unknown_param": "unknown parameter: {param}",
    "scenario.negative": "{param} must be non-negative",
    "scenario.not_adjustable": "not adjustable in scenarios: {param}",
    "scenario.not_positive": "{param} must be positive",
    "scenario.not_integer": "{param} must be a whole number",
    "scenario.compare_count": "choose between {min} and {max} saved scenarios to compare",
    "scenario.spares_range": "{base}: at most {have} spare engines are available after installing engines",
    "scenario.base_not_positive": "{base}: aircraft and sorties_per_week must be positive",
    "scenario.readiness_range": "{base}: required_ready_fraction must be in [0, 1]",
    "fleet.capacity": "{base}: {need} engines needed, pool has {have} (flight class {flight_class})",
    "work_order.not_found": "work order not found",
    "work_order.transition": "cannot {action} a work order that is {current}",
    "work_order.active_exists": "engine {engine} already has an open work order",
    "work_order.not_installed": "engine {engine} is not installed on an aircraft",
    "work_order.unknown_alert": "unknown alert code: {alert}",
    "work_order.assignment_missing": "assignment needs a bay and a day",
    "work_order.bay_range": "bay must be between 1 and {max}",
    "work_order.day_range": "assigned day must be between {min} and {max}",
    "work_order.detail_required": "a reason is required to {action}",
    "shock.count": "add between 1 and {max} shocks",
    "shock.window": "a shock must start on day 0 or later, last at least 1 day and end by day {max}",
    "shock.base_required": "a bay loss needs a base",
    "shock.severity_range": "{kind} severity must be between {min} and {max}",
    "assistant.not_configured": "the assistant is not configured: set GROQ_API_KEY or a local model in .env",
    "assistant.rate_limited": "the AI provider's free limit is reached; try again in {seconds} s",
    "assistant.auth": "the AI provider rejected the API key",
    "assistant.provider_error": "the AI provider returned an error ({status_code})",
    "assistant.unreachable": "the AI provider ({provider}) cannot be reached",
    "assistant.timeout": "the AI provider did not answer within {seconds} s",
    "assistant.question_length": "write a question of at most {max} characters",
    "assistant.empty_answer": "the AI provider returned an empty answer",
    "request.invalid": "invalid value for {field}",
    "server.error": "internal server error",
}


def _rebuild(cls, code, status, params):
    return cls(code, status=status, **params)


class NabizError(ValueError):
    """Kodlu hata. Bilinmeyen kod programlama hatasıdır (KeyError)."""

    status = 400

    def __init__(self, code: str, status: int | None = None, **params):
        self.code, self.params = code, params
        if status is not None:
            self.status = status
        super().__init__(MESSAGES[code].format(**params))

    def __reduce__(self):
        # süreç havuzundan dönebilsin (pickle) diye
        return _rebuild, (type(self), self.code, self.status, self.params)

    def body(self) -> dict:
        return {"detail": str(self), "code": self.code, "params": self.params}
