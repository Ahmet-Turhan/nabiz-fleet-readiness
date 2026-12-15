// Ekran 3: 30 günlük söküm planı (hangar x gün), iki politikanın aynı durumdaki planı ve yıllık karşılaştırma
import { useState } from 'react'
import { useApi, type Plan, type PlanCompare, type PlanItem } from '../api'
import { DayLink, ErrorBox, InfoTip, RiskChip, Skeleton, Term, type GlossKey } from '../ui'
import { translate, useLang } from '../i18n/lang'
import type { Key } from '../i18n/messages'
import { baseName, modeLabel, num, pct, signed, useDay } from '../lib'
import { planSummary } from '../summary'
import { csvSeparator, downloadCsv, planCsvRows, toCsv } from '../export'
import { WorkOrderButton } from '../components/WorkOrderButton'
import { useActiveWorkOrders } from '../workorders'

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
  const { t } = useLang()
  return (
    <div className="gantt" role="table" aria-label={t('pl.gantt')}>
      <div className="g-row g-head" role="row">
        <span role="columnheader" className="g-label"><span className="visually-hidden">{t('pl.bay')}</span></span>
        {Array.from({ length: H }, (_, i) => (
          <span role="columnheader" key={i} className="g-day" style={{ gridColumn: i + 2 }}>{plan.day + 1 + i}</span>
        ))}
      </div>
      {Object.keys(plan.capacity_load).flatMap((base) => lanes(plan, base).map((blocks, b) => (
        <div className="g-row" role="row" key={`${base}-${b}`}>
          <span role="rowheader" className="g-label">{t('pl.bay_n', { base: baseName(base), n: b + 1 })}</span>
          {blocks.map((k, i) => (
            <span key={i} role="cell" style={{ gridColumn: `${k.start + 2} / span ${Math.max(1, k.len)}` }}
              className={`job${k.item ? (k.item.risk === 'Critical' ? ' job--crit' : '') : ' job--busy'}`}
              title={k.item ? t('pl.block', { engine: k.item.serial, day: k.item.planned_day }) : t('pl.in_progress_title')}>
              {k.item ? k.item.serial : k.len > 2 ? t('pl.in_progress') : ''}
            </span>
          ))}
        </div>
      )))}
    </div>
  )
}

const KPIS: { key: string; label: Key; gl?: GlossKey; fmt: (v: number) => string; diff: (v: number) => string; higherBetter: boolean }[] = [
  { key: 'readiness_mean', label: 'kpi.readiness', gl: 'gl.mc', fmt: (v) => pct(v, 1), diff: (v) => translate('unit.pts', { n: signed(v * 100, 2) }), higherBetter: true },
  { key: 'unscheduled_removals', label: 'kpi.unscheduled_year', gl: 'gl.unscheduled', fmt: (v) => num(v, 1), diff: (v) => signed(v, 1), higherBetter: false },
  { key: 'wasted_life_mean', label: 'kpi.wasted', gl: 'gl.wasted', fmt: (v) => num(v, 1), diff: (v) => signed(v, 1), higherBetter: false },
  { key: 'kit_wait_mean', label: 'kpi.kit_wait', gl: 'gl.kit_wait', fmt: (v) => num(v, 1), diff: (v) => signed(v, 1), higherBetter: false },
  { key: 'total_cost', label: 'kpi.cost', fmt: (v) => num(v, 0), diff: (v) => signed(v, 1), higherBetter: false },
]

function Compare({ c }: { c: PlanCompare }) {
  const { t } = useLang()
  const opt = c.result.policies.optimized, rule = c.result.policies.rule_based
  const d = c.result.optimized_minus_rule_based ?? {}
  return (
    <div className="table-wrap">
      <table className="data">
        <caption className="table-caption">{t('pl.caption', { n: c.result.replications })}</caption>
        <thead><tr><th>{t('common.indicator')}</th><th className="r"><Term k="gl.optimized">{t('common.optimized')}</Term></th><th className="r"><Term k="gl.rule">{t('common.rule')}</Term></th><th className="r"><Term k="gl.ci95">{t('pl.col_diff')}</Term></th><th>{t('pl.col_verdict')}</th></tr></thead>
        <tbody>
          {KPIS.map((k) => {
            const x = d[k.key]
            const sig = x && x.ci95 != null && Math.abs(x.mean) > x.ci95
            const better = sig && (k.higherBetter ? x.mean > 0 : x.mean < 0)
            return (
              <tr key={k.key}>
                <td>{k.gl ? <Term k={k.gl}>{t(k.label)}</Term> : t(k.label)}</td>
                <td className="measured">{k.fmt(opt[k.key].mean)}</td>
                <td className="measured">{k.fmt(rule[k.key].mean)}</td>
                <td className="measured">{x ? `${k.diff(x.mean)} ± ${k.diff(x.ci95 ?? 0).slice(1)}` : ''}</td>
                <td>{!sig ? <span className="chip">{t('pl.no_diff')}</span> : better
                  ? <span className="chip chip--ok">{t('pl.opt_better')}</span> : <span className="chip chip--warn">{t('pl.rule_better')}</span>}</td>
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
  const { t, lang } = useLang()
  const [policy, setPolicy] = useState<'optimized' | 'rule_based'>('optimized')
  const plan = useApi<Plan>(`/plan?day=${day}&policy=${policy}`)
  const active = useActiveWorkOrders(day)
  const cmp = useApi<PlanCompare>('/plan/compare')
  const p = plan.data

  return (
    <section className="screen">
      {p && <p className="print-only print-head">{t('pl.print_head', { day: p.day, policy: t(p.policy === 'optimized' ? 'pl.optimized' : 'common.rule') })}</p>}
      <div className="screen-head">
        <h1>{t('nav.plan')}</h1>
        <p>{t('pl.lead')}</p>
      </div>
      {p && (() => {
        // en yüklü üs (7 gün) ve 7 gün içindeki sökümler
        const [bb, bl] = Object.entries(p.capacity_load).sort((a, b) => b[1].load_7d - a[1].load_7d)[0] ?? []
        return <p className="screen-sum">{planSummary({
          total: p.removals.length, week: p.removals.filter((r) => r.planned_day <= p.day + 7).length,
          partsRisk: p.removals.filter((r) => r.parts_risk_kits.length > 0).length,
          busiest: bb && bl ? { base: baseName(bb), load: pct(bl.load_7d) } : undefined,
        }, t)}</p>
      })()}

      <div className="toolbar">
        <div className="segmented" role="group" aria-label={t('pl.policy')}>
          <button type="button" className="btn" aria-pressed={policy === 'optimized'} onClick={() => setPolicy('optimized')}>{t('pl.optimized')}</button>
          <button type="button" className="btn" aria-pressed={policy === 'rule_based'} onClick={() => setPolicy('rule_based')}>{t('common.rule')}</button>
        </div>
        {p && (
          <p className="toolbar-note">
            <Term k="gl.bay">{t('pl.bay_load')}</Term>{' '}
            {Object.entries(p.capacity_load).map(([b, l], i) => (
              <span key={b}>{i > 0 && ', '}{baseName(b)} <span className="measured">{pct(l.load_7d)}</span></span>
            ))}
          </p>
        )}
        {p && (
          <div className="export no-print" role="group" aria-label={t('pl.export')}>
            <button type="button" className="btn" onClick={() => downloadCsv(`nabiz-plan-day${p.day}-${p.policy}-simulated.csv`,
              toCsv(planCsvRows(p, t, baseName, modeLabel), csvSeparator(lang)))}>{t('pl.csv')}</button>
            <button type="button" className="btn" onClick={() => window.print()}>{t('pl.print')}</button>
          </div>
        )}
      </div>

      {plan.error && <ErrorBox error={plan.error} />}
      {!p && !plan.error && <Skeleton rows={6} />}
      {p && <div className={plan.loading ? 'is-stale' : ''}><p className="panel-title">{t('pl.gantt')}<InfoTip k="gl.read_gantt" /></p><Gantt plan={p} /></div>}

      {p && (
        <>
          <h2 className="sub">{t('pl.removals', { n: p.removals.length })}</h2>
          {p.removals.length === 0 ? (
            <div className="empty"><strong>{t('pl.none_title')}</strong>{t('pl.none_text')}</div>
          ) : (
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>{t('common.engine')}</th><th>{t('pl.col_aircraft')}</th><th className="r">{t('pl.col_day')}</th><th className="r"><Term k="gl.bound">{t('pl.col_left')}</Term></th><th>{t('common.risk')}</th><th>{t('pl.col_fault')}</th><th>{t('pl.col_other')}</th><th className="no-print">{t('wo.col_action')}</th></tr></thead>
                <tbody>
                  {p.removals.map((r) => (
                    <tr key={r.serial} className={r.parts_risk_kits.length ? 'risk' : ''}>
                      <td><DayLink to={`/engines/${r.serial}`}>{r.serial}</DayLink></td>
                      <td>{r.aircraft_id}, {baseName(r.base_id)}</td>
                      <td className="measured">{r.planned_day}</td>
                      <td className="measured">{num(r.days_left)}</td>
                      <td><RiskChip risk={r.risk} /></td>
                      <td>{r.predicted_mode ? `${modeLabel(r.predicted_mode)}: ${r.kits.join(', ')}` : t('pl.no_signature')}
                        {r.parts_risk_kits.length > 0 && <> <span className="chip chip--parts">{t('chip.parts')}</span></>}</td>
                      <td>{t(r.in_other_plan ? 'pl.also' : 'pl.not')}</td>
                      <td className="no-print"><WorkOrderButton serial={r.serial} existing={active[r.serial]} source="plan" /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      <h2 className="sub">{t('pl.payoff')}</h2>
      {cmp.error && <ErrorBox error={cmp.error} />}
      {!cmp.data && !cmp.error && <Skeleton rows={3} />}
      {cmp.data && <Compare c={cmp.data} />}
      <p className="footnote">{t('pl.value')}</p>
    </section>
  )
}
