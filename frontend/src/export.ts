// Plan dışa aktarma (Faz 6, B5): saf fonksiyonlar, tarayıcı API'si yalnızca downloadCsv'de
import type { Plan } from './api'
import type { Key } from './i18n/messages'

type T = (key: Key, vars?: Record<string, string | number>) => string

/** Tek CSV hücresi: ayraç, tırnak veya satır sonu varsa tırnak içine alınır (RFC 4180). */
export function csvCell(v: string | number | boolean | null | undefined, sep: string): string {
  const s = v == null ? '' : String(v)
  return s.includes(sep) || /["\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

export function toCsv(rows: (string | number | boolean | null)[][], sep: string): string {
  return rows.map((r) => r.map((c) => csvCell(c, sep)).join(sep)).join('\r\n') + '\r\n'
}

/** Türkçe Excel ayraç olarak noktalı virgül bekler; İngilizce virgül. */
export const csvSeparator = (lang: string) => (lang === 'tr' ? ';' : ',')

/** Söküm planı satırları. Sayılar tam sayı (ondalık ayraç sorunu yok); simüle veri sütunla etiketlenir. */
export function planCsvRows(p: Plan, t: T, base: (id: string) => string, mode: (m: string) => string) {
  const head: Key[] = ['csv.sim_day', 'csv.policy', 'csv.engine', 'csv.aircraft', 'csv.base', 'csv.planned_day',
    'csv.days_left', 'csv.risk', 'csv.fault', 'csv.kits', 'csv.parts_risk', 'csv.other_plan', 'csv.data']
  const yes = t('csv.yes'), no = t('csv.no')
  return [head.map((k) => t(k)), ...p.removals.map((r) => [
    p.day, t(p.policy === 'optimized' ? 'pl.optimized' : 'common.rule'), r.serial, r.aircraft_id ?? '', base(r.base_id),
    r.planned_day, Math.round(r.days_left), t(`risk.${r.risk}` as Key), r.predicted_mode ? mode(r.predicted_mode) : '',
    r.kits.join(' '), r.parts_risk_kits.join(' '), r.in_other_plan ? yes : no, t('csv.simulated'),
  ])]
}

/** UTF-8 BOM ile indirme: Excel Türkçe karakterleri doğru açar. */
export function downloadCsv(name: string, csv: string) {
  const url = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.append(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
