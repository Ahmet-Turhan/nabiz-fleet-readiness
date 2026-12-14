// Ekran başı cümle özetleri (Faz 6, A4/A5). Saf fonksiyonlar: çeviri fonksiyonu dışarıdan gelir, böylece
// React'sız test edilebilir. Cümleler yalnızca verilen sayılardan ve SHAP sıralamasından kurulur, neden iddia etmez.
import type { Key } from './i18n/messages'

export type T = (key: Key, vars?: Record<string, string | number>) => string

/** ["a"] -> "a", ["a","b"] -> "a and b", ["a","b","c"] -> "a, b and c" */
export function joinList(items: string[], t: T) {
  if (items.length <= 1) return items.join('')
  return `${items.slice(0, -1).join(', ')} ${t('sum.and')} ${items[items.length - 1]}`
}

/** Ömrü kısaltan (negatif SHAP) en güçlü sinyaller, sensör adına göre tekrarsız. */
export function drivers(reasons: { name: string; shap: number }[], max = 2) {
  const out: string[] = []
  for (const r of [...reasons].filter((r) => r.shap < 0).sort((a, b) => a.shap - b.shap)) {
    if (!out.includes(r.name)) out.push(r.name)
    if (out.length === max) break
  }
  return out
}

/** Motor ekranı: "Söküm en erken X gün içinde gerekiyor; büyük ihtimalle Y. Ömrü en çok kısaltan sinyaller: a ve b." */
export function engineSummary(e: { lo: string; mid: string; drivers: string[] }, t: T) {
  const life = t('sum.ed_life', { lo: e.lo, mid: e.mid })
  const why = e.drivers.length
    ? t('sum.ed_drivers', { list: joinList(e.drivers, t), n: e.drivers.length })
    : t('sum.ed_no_drivers')
  return `${life} ${why}`
}
