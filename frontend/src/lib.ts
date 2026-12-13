// Ortak yardımcılar: gün (URL'de ?day=N), etiketler, formatlar
import { useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { DiagnosisStatus, EngineRow } from './api'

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

/** Gün parametresini koruyarak link üretir. */
export const pct = (v: number, digits = 0) => `${(v * 100).toFixed(digits)} %`
export const num = (v: number, digits = 1) => v.toFixed(digits)
export const signed = (v: number, digits = 1) => `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v).toFixed(digits)}`

const BASE_NAMES: Record<string, string> = { TRN: 'Training', AIR: 'Airlift', PAT: 'Patrol' }
export const baseName = (id: string) => BASE_NAMES[id] ?? id
export const positionName = (p: number | null) => (p === 1 ? 'left' : p === 2 ? 'right' : '')

export const MODE_LABEL: Record<string, string> = {
  fan: 'Fan', HPC: 'HPC', HPT: 'HPT', LPT: 'LPT', 'LPC+HPC': 'LPC + HPC', 'HPT+LPT': 'HPT + LPT',
  'fan+LPC+HPC+HPT+LPT': 'All modules',
}
export const modeLabel = (m: string | null) => (m ? MODE_LABEL[m] ?? m : '')

export function diagnosisText(status: DiagnosisStatus, mode: string | null) {
  if (status === 'no_clear_signature') return 'No clear fault signature'
  if (status === 'low_confidence') return `${modeLabel(mode)} likely, low confidence`
  return `${modeLabel(mode)} predicted`
}

export const STATUS_LABEL: Record<EngineRow['status'], string> = {
  installed: 'Installed', in_maintenance: 'In maintenance', failed: 'Failed, awaiting change',
  spare: 'Spare', in_overhaul: 'In depot overhaul',
}

export const SENSOR_LABEL: Record<string, string> = {
  r_T50_mean: 'T50 deviation (LPT outlet temperature)', r_T48_mean: 'T48 deviation (HPT outlet temperature)',
  r_T30_mean: 'T30 deviation (HPC outlet temperature)', r_Nc_mean: 'Nc deviation (core speed)',
  r_Ps30_mean: 'Ps30 deviation (HPC outlet static pressure)', r_Wf_mean: 'Wf deviation (fuel flow)',
  alt_max: 'Max altitude', mach_mean: 'Mean Mach',
}
