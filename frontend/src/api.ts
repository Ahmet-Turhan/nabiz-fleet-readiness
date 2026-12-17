// API istemcisi ve yanıt tipleri (src/nabiz/api ile aynı sözleşme)
import { useEffect, useState } from 'react'

const BASE = import.meta.env.VITE_API_BASE ?? '/api'

export type Risk = 'Critical' | 'Warning' | 'Normal' | null
export type DiagnosisStatus = 'no_clear_signature' | 'low_confidence' | 'diagnosed'

export interface Diagnosis {
  probabilities: Record<string, number>
  predicted_mode: string | null
  confidence: number
  status: DiagnosisStatus
}
export interface LabelParts {
  kind: 'sensor' | 'plain' | 'unknown'; code: string; stat?: 'mean' | 'std'; cruise?: boolean; window?: string | null
}
// label: API'nin İngilizce metni; arayüz label_parts'tan kendi dilinde kurar
export interface Reason { feature: string; label: string; label_parts?: LabelParts; shap_flights: number; effect: string }

export interface EngineRow {
  engine_id: string                // iç anahtar (veri seti kaynağı)
  serial: string                   // kurgusal seri numarası, görünen kimlik (ESN-12345)
  status: 'installed' | 'in_maintenance' | 'failed' | 'spare' | 'in_overhaul'
  aircraft_id: string | null
  position: number | null
  base_id: string
  flights_flown: number
  rul_low: number
  rul_mid: number
  rul_high: number
  days_left: number
  days_mid: number
  days_high: number
  hours_per_flight: number
  risk: Risk
  diagnosis: Diagnosis
  parts_risk_kits: string[]
  planned_removal_day: number | null
  top_reasons?: Reason[]
  expected_return_day?: number
}

export interface BaseSummary {
  base_id: string; name: string; assigned: number; ready: number; readiness: number; required: number
  below_demand: boolean; in_maintenance: number; spares: number; critical: number; warning: number
  critical_backlog: number; parts_risk: number; nmcm: number; nmcs: number
}
export interface FleetSummary {
  day: number; horizon_days: number
  fleet: { assigned: number; ready: number; readiness: number; nmcm: number; nmcs: number }
  bases: BaseSummary[]
  readiness_trend: { day: number; readiness: number }[]
  notice: string
}
export interface ManagerSummary {
  day: number
  today: { assigned: number; ready: number; readiness: number; nmcm: number; nmcs: number
    bases: { base_id: string; readiness: number; required: number; below_demand: boolean; assigned: number; ready: number }[] }
  window: { from_day: number; to_day: number; days: number; mc_mean: number; base_days_below: number; nmcm_days: number; nmcs_days: number }
  risk: { critical: number; warning: number; critical_unplanned: number; parts_risk: number }
  actions: Record<WoStatus, number> & { overtaken: number }
  alerts: { total: number; top: string | null }
  outlook: { replications: number; mc_mean: number; mc_p10: number; rule_mc_mean: number; unscheduled_rate: number
    rule_unscheduled_rate: number; cost_change: number | null } | null
  notice: string
}
export type WoStatus = 'open' | 'assigned' | 'completed' | 'cancelled'
export interface WorkOrder {
  work_order_id: number; engine_id: string; serial: string; base_id: string; aircraft_id: string | null
  source: 'alert' | 'plan' | 'manual'; source_alert: string | null; created_sim_day: number; planned_day: number | null
  kits: string[]; assigned_bay: number | null; assigned_day: number | null; status: WoStatus; note: string | null
  created_at: string; updated_at: string; sim_status: EngineRow['status']; overtaken: boolean
}
export interface WoLog { log_id: number; action: string; from_status: WoStatus | null; to_status: WoStatus; role: 'planner' | 'manager'; sim_day: number; detail: string | null; created_at: string }
export interface WorkOrderDetail extends WorkOrder { log: WoLog[]; capacity: number }
export interface WorkOrderList { day: number; counts: Record<WoStatus, number>; work_orders: WorkOrder[]; note: string }
export interface Alert { code: string; severity: number; count: number; subjects: string[]; link: string }
export interface AlertAccuracy {
  engines: number; flights: number; late_miss_rate: number; critical_flags_within_warning: number
  early_flag_true_days_median: number
  lead_time: { engines_flagged: number; engines_missed: number; mean_flights: number; median_flights: number; mean_days: number; median_days: number }
  early_alarms: { limit_days: number; count: number; per_1000_flights: number }
  levels: Record<'critical' | 'warning_or_worse', { limit_days: number; flagged: number; truly_within: number; recall: number; precision: number }>
}
export interface Alerts { day: number; total: number; alerts: Alert[] }
export interface EngineList { day: number; count: number; engines: EngineRow[] }
export interface EngineDetail extends EngineRow {
  day: number
  source: { subset: string; unit: number; flight_class: number }
  rul_history: { flight: number; rul_low: number; rul_mid: number; rul_high: number }[]
  sensor_trends: Record<string, number[]>
  reasons: Reason[]
  required_kits: string[]
}
export interface PlanItem {
  engine_id: string; serial: string; aircraft_id: string | null; base_id: string; planned_day: number; days_left: number
  risk: Risk; predicted_mode: string | null; kits: string[]; parts_risk_kits: string[]; in_other_plan: boolean
}
export interface Plan {
  day: number; policy: 'optimized' | 'rule_based'; horizon_days: number; change_days: number
  removals: PlanItem[]
  capacity_load: Record<string, { capacity: number; daily_used: number[]; load_7d: number; load_30d: number }>
  note: string
}
export interface Stat { mean: number; p5: number; p10?: number; p95: number }
export interface ScenarioResult {
  replications: number
  policies: Record<string, Record<string, Stat>>
  optimized_minus_rule_based?: Record<string, { mean: number; ci95: number | null }>
}
export interface PlanCompare { scenario: string; result: ScenarioResult; note: string }
export interface Kit {
  kit_id: string; on_hand: number; in_transit: number; waiting_overhauls: number; base_stock: number
  lead_time_days: number; kit_cost: number; history: number[]
}
export interface Parts {
  day: number; kits: Kit[]
  in_overhaul: { engine_id: string; serial: string; base_id: string; expected_return_day: number | null }[]
  parts_risk_engines: { engine_id: string; serial: string; base_id: string; days_left: number; kits: string[] }[]
}
export type ShockKind = 'supplier' | 'bay_loss' | 'surge'
export interface ShockItem { kind: ShockKind; start: number; duration: number; severity: number; base?: string | null }
export interface ShockOptions { max_shocks: number; horizon_days: number; supplier: [number, number]; surge: [number, number]; bays: Record<string, number> }
interface BaseShock { base: number; shock: number }
export interface ShockRun {
  shocks: ShockItem[]; policy: string; replications: number
  shock_window: { start: number; end: number }
  affected: { start: number; end: number; days: number; recovered: boolean }
  daily: { smoothing_days: number; base_mc: number[]; shock_mc: number[]; shock_mc_p10: number[] }
  summary: { year_mc: BaseShock; affected_mc: BaseShock; lowest_mc: BaseShock & { day: number }; lost_aircraft_days: BaseShock
    affected_nmcm_days: BaseShock; affected_nmcs_days: BaseShock; unscheduled_removals: BaseShock; total_cost: BaseShock }
}
export interface Param { key: string; label: string; default: number; min: number; max: number; step: number; unit: string }
export interface ScenarioRun {
  scenario_id: number; name: string; overrides: Record<string, number>
  result: ScenarioResult; baseline: ScenarioResult; recommended_minus_baseline: Record<string, number>
}
export interface SavedScenario { scenario_id: number; name: string; overrides: Record<string, number>; created_at: string; runs: number }
export interface ScenarioCompare { scenarios: { scenario_id: number; name: string; overrides: Record<string, number>; result: ScenarioResult }[] }
export interface StockRow {
  service_level: number; policy: string; stock_investment: number; stock: Record<string, number>
  readiness_mean: number; unscheduled_removals: number; kit_wait_mean: number; total_cost: number
}

/** API hatası: code + params arayüzde çevrilir (src/nabiz/errors.py), message İngilizce yedek metindir. */
export class ApiError extends Error {
  code: string
  params: Record<string, string | number>
  constructor(code: string, message: string, params: Record<string, string | number> = {}) {
    super(message)
    this.code = code
    this.params = params
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response
  try {
    r = await fetch(BASE + path, init)
  } catch (e) {
    throw new ApiError('network', (e as Error).message)
  }
  if (!r.ok) {
    const body = await r.json().catch(() => null)
    if (typeof body?.code === 'string') throw new ApiError(body.code, String(body.detail ?? body.code), body.params ?? {})
    throw new ApiError('http', r.statusText || `HTTP ${r.status}`, { status: r.status })
  }
  return r.json() as Promise<T>
}

export const postScenario = (name: string, overrides: Record<string, number>) =>
  request<ScenarioRun>('/scenarios', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, overrides }),
  })

export const postShock = (shocks: ShockItem[]) => postJson<ShockRun>('/scenarios/shock', { shocks })

const postJson = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const postWorkOrder = (body: { engine: string; sim_day: number; role: string; source: string; source_alert?: string | null; note?: string }) =>
  postJson<WorkOrderDetail>('/work-orders', body)

export const postWorkOrderAction = (id: number, body: { action: string; sim_day: number; role: string; bay?: number; day?: number; detail?: string }) =>
  postJson<WorkOrderDetail>(`/work-orders/${id}/actions`, body)

// NABIZ Asistan (Faz 8): salt-okur; anahtar sunucuda kalır, istemci sadece sağlayıcı türünü görür
export interface AssistantStatus { configured: boolean; provider: 'groq' | 'local' | 'remote'; model: string | null; data_leaves_computer: boolean }
export interface AssistantSource { tool: string; args: Record<string, unknown>; api: string | null; ok: boolean }
export interface AssistantAnswer {
  answer: string; lang: 'en' | 'tr'; day: number; refused: boolean; sources: AssistantSource[]
  numbers: { checked: number; unverified: string[] }; model: string; provider: string; latency_ms: number
}
export const postAsk = (body: { question: string; lang: string; day: number; history: { question: string; answer: string }[] }) =>
  postJson<AssistantAnswer>('/assistant/ask', body)

interface Loaded<T> { key: string; data?: T; error?: ApiError }

/** GET isteği; yeni istek yüklenirken önceki veri ekranda kalır (titreme olmaz). */
export function useApi<T>(path: string) {
  const [state, setState] = useState<Loaded<T>>({ key: '' })
  useEffect(() => {
    if (!path) return            // boş yol: istek yok (koşullu veri)
    let live = true
    request<T>(path)
      .then((data) => live && setState({ key: path, data }))
      .catch((e: unknown) => live && setState((s) => ({
        key: path, data: s.data, error: e instanceof ApiError ? e : new ApiError('http', String(e)),
      })))
    return () => { live = false }
  }, [path])
  return { data: state.data, error: state.key === path ? state.error : undefined, loading: state.key !== path }
}
