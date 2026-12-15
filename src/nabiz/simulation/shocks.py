"""Senaryo şokları (Faz 7, C3): belirli bir gün aralığında etkili, beklenmedik olaylar.

supplier : pencerede verilen kit siparişlerinin teslim süresi x severity
bay_loss : pencerede üsteki severity kadar hangar kullanılamaz (planlayıcı dolu görür)
surge    : pencerede uçuş temposu x severity (üs veya tüm filo); ek uçuşlar ayrı rastgele akıştan
Şok yoksa simülasyon eskisiyle birebir aynıdır (testle denetlenir).
"""
from __future__ import annotations

from dataclasses import dataclass

KINDS = ("supplier", "bay_loss", "surge")


@dataclass(frozen=True)
class Shock:
    kind: str
    start: int                 # ilk etkili gün
    duration: int              # gün sayısı
    severity: float            # supplier/surge: çarpan; bay_loss: kaybedilen hangar sayısı
    base: str | None = None    # bay_loss için zorunlu; surge için boşsa tüm filo; supplier için kullanılmaz

    @property
    def end(self) -> int:      # ilk etkisiz gün
        return self.start + self.duration

    def active(self, day: float) -> bool:
        return self.start <= day < self.end

    def hits(self, base: str) -> bool:
        return self.base is None or self.base == base
