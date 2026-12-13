// Ekran 3: 30 günlük söküm planı (hangar x gün), iki politikanın aynı durumdaki planı ve yıllık karşılaştırma
import { useState } from 'react'
import { useApi, type Plan, type PlanCompare, type PlanItem } from '../api'
import { DayLink, ErrorBox, RiskChip, Skeleton } from '../ui'
import { baseName, modeLabel, num, pct, signed, useDay } from '../lib'

interface Block { start: number; len: number; item?: PlanItem }

/** Hangar şeritleri: devam eden işler önce, sonra planlı sökümler ilk boş hangara (açgözlü yerleştirme). */
function lanes(plan: Plan, base: string): Block[][] {
  const H = plan.horizon_days, dur = plan.change_days
  const load = plan.capacity_load[base]
  const items = plan.removals.filter((r) => r.base_id === base)
  const planned = Array(H).fill(0)
  for (const it of items) for (let k = 0; k < dur; k++) { const i = it.planned_day - plan.day - 1 + k; if (i >= 0 && i < H) planned[i]++ }
  const busy = load.daily_used.map((u, i) => u - planned[i])
  const occ: boolean[][] = Array.from({ length: load.capacity }, () => Array(H).fill(false))
  const out: Block[][] = Array.from({ length: load.capacity }, () => [])
  for (let b = 0; b < load.capacity; b++) {
    let start = -1
    for (let i = 0; i <= H; i++) {
      const on = i < H && busy[i] > b
      if (on) occ[b][i] = true
      if (on && start < 0) start = i
      if (!on && start >= 0) { out[b].push({ start, len: i - start }); start = -1 }
    }
  }
  for (const it of [...items].sort((a, b) => a.planned_day - b.planned_day)) {
    const s = it.planned_day - plan.day - 1
    const span = [...Array(dur).keys()].map((k) => s + k).filter((i) => i >= 0 && i < H)
    const b = occ.findIndex((row) => span.every((i) => !row[i]))
    const lane = b < 0 ? 0 : b
    span.forEach((i) => { occ[lane][i] = true })
    out[lane].push({ start: Math.max(0, s), len: span.length, item: it })
  }
  return out
}

function Gantt({ plan }: { plan: Plan }) {
  const H = plan.horizon_days
  return (
    <div className="gantt" role="table" aria-label="Engine-change bays over the next 30 days">
      <div className="g-row g-head" role="row">
        <span role="columnheader" className="g-label"><span className="visually-hidden">Bay</span></span>
        {Array.from({ length: H }, (_, i) => (
          <span role="columnheader" key={i} className="g-day" style={{ gridColumn: i + 2 }}>{plan.day + 1 + i}</span>
        ))}
      </div>
      {Object.keys(plan.capacity_load).flatMap((base) => lanes(plan, base).map((blocks, b) => (
        <div className="g-row" role="row" key={`${base}-${b}`}>
          <span role="rowheader" className="g-label">{baseName(base)}, bay {b + 1}</span>
          {blocks.map((k, i) => (
            <span key={i} role="cell" style={{ gridColumn: `${k.start + 2} / span ${Math.max(1, k.len)}` }}
              className={`job${k.item ? (k.item.risk === 'Critical' ? ' job--crit' : '') : ' job--busy'}`}
              title={k.item ? `${k.item.engine_id}, day ${k.item.planned_day}` : 'Change in progress'}>
              {k.item ? k.item.engine_id : k.len > 2 ? 'in progress' : ''}
            </span>
          ))}
        </div>
      )))}
    </div>
  )
}

const KPIS: { key: string; label: string; fmt: (v: number) => string; diff: (v: number) => string; higherBetter: boolean }[] = [
  { key: 'readiness_mean', label: 'Engine-related readiness', fmt: (v) => pct(v, 1), diff: (v) => `${signed(v * 100, 2)} pts`, higherBetter: true },
  { key: 'unscheduled_removals', label: 'Unscheduled removals per year', fmt: (v) => num(v, 1), diff: (v) => signed(v, 1), higherBetter: false },
  { key: 'wasted_life_mean', label: 'Life left unused at removal (flights, sim only)', fmt: (v) => num(v, 1), diff: (v) => signed(v, 1), higherBetter: false },
  { key: 'kit_wait_mean', label: 'Mean kit wait (days)', fmt: (v) => num(v, 1), diff: (v) => signed(v, 1), higherBetter: false },
  { key: 'total_cost', label: 'Total cost (relative units)', fmt: (v) => num(v, 0), diff: (v) => signed(v, 1), higherBetter: false },
]

function Compare({ c }: { c: PlanCompare }) {
  const opt = c.result.policies.optimized, rule = c.result.policies.rule_based
  const d = c.result.optimized_minus_rule_based ?? {}
  return (
    <div className="table-wrap">
      <table className="data">
        <caption className="table-caption">Recommended (optimized) against rule-based over one year, normal conditions, {c.result.replications} paired replications</caption>
        <thead><tr><th>Indicator</th><th className="r">Optimized</th><th className="r">Rule-based</th><th className="r">Difference, 95 % CI</th><th>Verdict</th></tr></thead>
        <tbody>
          {KPIS.map((k) => {
            const x = d[k.key]
            const sig = x && x.ci95 != null && Math.abs(x.mean) > x.ci95
            const better = sig && (k.higherBetter ? x.mean > 0 : x.mean < 0)
            return (
              <tr key={k.key}>
                <td>{k.label}</td>
                <td className="measured">{k.fmt(opt[k.key].mean)}</td>
                <td className="measured">{k.fmt(rule[k.key].mean)}</td>
                <td className="measured">{x ? `${k.diff(x.mean)} ± ${k.diff(x.ci95 ?? 0).slice(1)}` : ''}</td>
                <td>{!sig ? <span className="chip">No clear difference</span> : better
                  ? <span className="chip chip--ok">Optimized better</span> : <span className="chip chip--warn">Rule-based better</span>}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default function PlanPage() {
  const [day] = useDay()
  const [policy, setPolicy] = useState<'optimized' | 'rule_based'>('optimized')
  const plan = useApi<Plan>(`/plan?day=${day}&policy=${policy}`)
  const cmp = useApi<PlanCompare>('/plan/compare')
  const p = plan.data

  return (
    <section className="screen">
      <div className="screen-head">
        <h1>Maintenance plan</h1>
        <p>Next 30 days by engine-change bay, for today's fleet state. The plan is recomputed every 7 days.</p>
      </div>

      <div className="toolbar">
        <div className="segmented" role="group" aria-label="Planning policy">
          <button type="button" className="btn" aria-pressed={policy === 'optimized'} onClick={() => setPolicy('optimized')}>Optimized (recommended)</button>
          <button type="button" className="btn" aria-pressed={policy === 'rule_based'} onClick={() => setPolicy('rule_based')}>Rule-based</button>
        </div>
        {p && (
          <p className="toolbar-note">
            Bay load, next 7 days:{' '}
            {Object.entries(p.capacity_load).map(([b, l], i) => (
              <span key={b}>{i > 0 && ', '}{baseName(b)} <span className="measured">{pct(l.load_7d)}</span></span>
            ))}
          </p>
        )}
      </div>

      {plan.error && <ErrorBox error={plan.error} />}
      {!p && !plan.error && <Skeleton rows={6} />}
      {p && <div className={plan.loading ? 'is-stale' : ''}><Gantt plan={p} /></div>}

      {p && (
        <>
          <h2 className="sub">Planned removals ({p.removals.length})</h2>
          {p.removals.length === 0 ? (
            <div className="empty"><strong>No removal in the next 30 days</strong>No engine is close enough to its conservative bound to justify a removal yet.</div>
          ) : (
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>Engine</th><th>Aircraft</th><th className="r">Planned day</th><th className="r">Days left (bound)</th><th>Risk</th><th>Predicted fault, kits</th><th>Other policy</th></tr></thead>
                <tbody>
                  {p.removals.map((r) => (
                    <tr key={r.engine_id} className={r.parts_risk_kits.length ? 'risk' : ''}>
                      <td><DayLink to={`/engines/${r.engine_id}`}>{r.engine_id}</DayLink></td>
                      <td>{r.aircraft_id}, {baseName(r.base_id)}</td>
                      <td className="measured">{r.planned_day}</td>
                      <td className="measured">{num(r.days_left)}</td>
                      <td><RiskChip risk={r.risk} /></td>
                      <td>{r.predicted_mode ? `${modeLabel(r.predicted_mode)}: ${r.kits.join(', ')}` : 'no clear signature'}
                        {r.parts_risk_kits.length > 0 && <> <span className="chip chip--parts">Parts risk</span></>}</td>
                      <td>{r.in_other_plan ? 'also planned' : 'not planned'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      <h2 className="sub">Does optimization pay off?</h2>
      {cmp.error && <ErrorBox error={cmp.error} />}
      {!cmp.data && !cmp.error && <Skeleton rows={3} />}
      {cmp.data && <Compare c={cmp.data} />}
      <p className="footnote">
        Honest result: under normal conditions the two plans are statistically indistinguishable. The measured gain comes from
        ordering kits for the predicted fault mode before removal, which pays off when lead times grow (see Scenario lab).
      </p>
    </section>
  )
}
