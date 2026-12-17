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

/** Motor ekranı: aciliyet (temkinli sınıra göre: hafta / ay / sonra) + öne çıkan sinyaller. Sayılar kartlarda. */
// Takılı olmayan motorda (bakımda, arızalı, depoda) ömür cümlesi yerine durum söylenir: söküm zaten başlamıştır.
export function engineSummary(e: { loDays: number; drivers: string[]; status?: string }, t: T) {
  const life = e.status ? `${e.status}.` : t(e.loDays < 7 ? 'sum.ed_week' : e.loDays < 30 ? 'sum.ed_month' : 'sum.ed_later')
  const why = e.drivers.length
    ? t('sum.ed_drivers', { list: joinList(e.drivers, t), n: e.drivers.length })
    : t('sum.ed_no_drivers')
  return `${life} ${why}`
}

/** Plan ekranı: 30 günde kaç söküm ve kaçında parça riski (ayrıntı Gantt ve tabloda). */
export function planSummary(p: { total: number; partsRisk: number }, t: T) {
  if (p.total === 0) return t('sum.pl_none')
  return [t('sum.pl_count', { n: p.total }), p.partsRisk ? t('sum.pl_parts', { n: p.partsRisk }) : t('sum.pl_parts_ok')].join(' ')
}

/** Parça ekranı: stoksuz kit türü ve parça riskli motor (depodakiler tabloda). */
export function partsSummary(p: { emptyKits: number; kitTypes: number; partsRisk: number }, t: T) {
  return [
    p.emptyKits ? t('sum.pa_stock', { n: p.emptyKits, total: p.kitTypes }) : t('sum.pa_stock_ok'),
    p.partsRisk ? t('sum.pa_risk', { n: p.partsRisk }) : t('sum.pa_risk_ok'),
  ].join(' ')
}

/** Senaryo darboğazı: kaybedilen uçak-günlerin çoğu yedek motor beklemesi mi (NMCS), bakım kapasitesi mi (NMCM)? */
export function bottleneck(d: { nmcm: number; nmcs: number }, pct: (v: number) => string, t: T) {
  const total = d.nmcm + d.nmcs
  if (total <= 0) return t('sum.sc_no_down')
  return d.nmcs >= d.nmcm ? t('sum.sc_supply', { pct: pct(d.nmcs / total) }) : t('sum.sc_maint', { pct: pct(d.nmcm / total) })
}
