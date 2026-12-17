// Ortak yardımcılar: gün (URL'de ?day=N), dile göre etiketler ve formatlar
import { useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { Alert, ApiError, DiagnosisStatus, EngineRow, Reason } from './api'
import { maybe, translate } from './i18n/lang'

export { num, pct, signed } from './i18n/lang'

export const HORIZON = 365

/** Simülasyon günü URL'de tutulur: link paylaşılabilir, geri tuşu çalışır. */
export function useDay(): [number, (d: number) => void] {
  const [params, setParams] = useSearchParams()
  const day = Math.min(HORIZON, Math.max(0, Number(params.get('day')) || 0))
  const setDay = useCallback((d: number) => {
    setParams((p) => {
      const n = new URLSearchParams(p)
      const v = Math.min(HORIZON, Math.max(0, d))
      if (v === 0) n.delete('day')
      else n.set('day', String(v))
      return n
    })
  }, [setParams])
  return [day, setDay]
}

export const baseName = (id: string) => maybe(`base.${id}`, id)
export const baseFull = (id: string) => maybe(`base.${id}.full`, id)
export const positionName = (p: number | null) => (p === 1 || p === 2 ? translate(`pos.${p}`) : '')
export const statusLabel = (s: EngineRow['status']) => translate(`status.${s}`)

const ALL_MODES = 'fan+LPC+HPC+HPT+LPT'
const MODE_LABEL: Record<string, string> = { fan: 'Fan', 'LPC+HPC': 'LPC + HPC', 'HPT+LPT': 'HPT + LPT' }
export const modeLabel = (m: string | null) => (!m ? '' : m === ALL_MODES ? translate('mode.all') : MODE_LABEL[m] ?? m)

export function diagnosisText(status: DiagnosisStatus, mode: string | null) {
  if (status === 'no_clear_signature') return translate('diag.none')
  return translate(status === 'low_confidence' ? 'diag.low' : 'diag.predicted', { mode: modeLabel(mode) })
}

/** SHAP özelliğinin sadece sensör/özellik adı (ör. "exhaust gas temperature (EGT)"). */
export function featureName(r: Reason) {
  const p = r.label_parts
  if (p?.kind === 'sensor') return maybe(`sensor.${p.code}`, p.code)
  if (p?.kind === 'plain') return maybe(`plain.${p.code}`, r.label)
  return r.label
}

/** Tam etiket: "exhaust gas temperature (EGT) deviation, last 5 flights". thisFlight=false ise "bu uçuş" eki atılır. */
export function featureLabel(r: Reason, thisFlight = true) {
  const p = r.label_parts
  if (p?.kind !== 'sensor') return featureName(r)
  const window = p.window ?? 'none'
  const label = translate('feat.label', {
    sensor: featureName(r), stat: translate(p.stat === 'mean' ? 'feat.mean' : 'feat.std'),
    cruise: p.cruise ? translate('feat.cruise') : '', window: maybe(`feat.w.${window}`, window),
  })
  const tail = `, ${translate('feat.w.none')}`
  return !thisFlight && label.endsWith(tail) ? label.slice(0, -tail.length) : label
}

/** Sensör trendi seçici: "r_T50_mean" -> "T50 deviation (exhaust gas temperature (EGT))". */
export function trendLabel(key: string) {
  const m = /^r_([A-Za-z0-9]+)_(mean|std)$/.exec(key)
  if (!m) return maybe(`plain.${key}`, key)
  return translate('feat.option', { code: m[1], stat: translate(m[2] === 'mean' ? 'feat.mean' : 'feat.std'), sensor: maybe(`sensor.${m[1]}`, m[1]) })
}

/** Senaryo parametresinin etiketi anahtardan (ör. bases.TRN.aircraft); bilinmeyen anahtarda yedek metin. */
export function paramLabel(key: string, fallback = key) {
  const k = key.split('.')
  if (k[0] === 'bases' && k.length === 3) return maybe(`param.${k[2]}`, fallback, { base: baseFull(k[1]) })
  if (k[0] === 'modules' && k.length === 3) return translate('param.module_lead', { module: modeLabel(k[1]) })
  return maybe(`param.${k[k.length - 1]}`, fallback)
}

/** API hatasının seçili dildeki metni: "err.<code>" + parametreler (parametre ve üs adları da çevrilir). */
export function errorText(e: ApiError) {
  const p: Record<string, string | number> = { ...e.params }
  if (typeof p.param === 'string') p.param = paramLabel(p.param)
  if (typeof p.base === 'string' && e.code !== 'scenario.unknown_base') p.base = baseFull(p.base)
  return maybe(`err.${e.code}`, e.message, p)
}

/** Öncelikli uyarının metni (filo özeti ve günlük brifing aynı cümleyi kullanır). */
export function alertText(a: Alert) {
  const names = a.subjects.map((x) => (x.startsWith('ESN-') ? x : baseName(x)))
  const head = names.slice(0, 3).join(', ')
  const list = names.length > 3 ? translate('alert.more', { list: head, n: names.length - 3 }) : head
  return maybe(`alert.${a.code}`, a.code, { n: a.count, list })
}
