// Ekran 5: "ne olursa" senaryosu (iki politika, aynı seed'ler) + hizmet seviyesine göre stok yatırımı ve hazırlık
import { useState } from 'react'
import { postScenario, useApi, type Param, type ScenarioRun, type Stat, type StockRow } from '../api'
import XYChart from '../components/XYChart'
import { ErrorBox, Skeleton } from '../ui'
import { num, pct, signed } from '../lib'

const MAIN = ['tempo_factor', 'lead_time_factor', 'kit_service_level']

function fmtParam(p: Param, v: number) {
  if (p.key === 'kit_service_level' || p.key.endsWith('required_ready_fraction')) return pct(v)
  if (p.unit === '×') return `${num(v, 1)}×`
  return `${v}${p.unit ? ` ${p.unit}` : ''}`
}

function DistRow({ label, s, lo, goal }: { label: string; s: Stat; lo: number; goal: number }) {
  const at = (v: number) => ((v - lo) / (1 - lo)) * 100
  return (
    <div className="dist-row">
      <span>{label}</span>
      <div className="dist-track" style={{ '--goal': at(goal) } as React.CSSProperties}>
        <span className="dist-range" style={{ '--a': at(s.p5), '--b': Math.max(at(s.p95), at(s.p5) + 0.5) } as React.CSSProperties} />
        <span className="dist-mean" style={{ '--m': at(s.mean) } as React.CSSProperties} />
      </div>
      <span className="measured">{pct(s.mean, 1)}</span>
    </div>
  )
}

const ROWS: { key: string; label: string; fmt: (v: number) => string; d: (v: number) => string; up: boolean }[] = [
  { key: 'readiness_mean', label: 'Readiness (engine-related)', fmt: (v) => pct(v, 1), d: (v) => `${signed(v * 100, 1)} pts`, up: true },
  { key: 'shortfall_days', label: 'Base-days below demand', fmt: (v) => num(v, 1), d: (v) => signed(v, 1), up: false },
  { key: 'unscheduled_removals', label: 'Unscheduled removals', fmt: (v) => num(v, 1), d: (v) => signed(v, 1), up: false },
  { key: 'kit_wait_mean', label: 'Mean kit wait (days)', fmt: (v) => num(v, 1), d: (v) => signed(v, 1), up: false },
  { key: 'total_cost', label: 'Total cost (relative)', fmt: (v) => num(v, 0), d: (v) => signed(v, 1), up: false },
]

function Result({ r }: { r: ScenarioRun }) {
  const so = r.result.policies.optimized, sr = r.result.policies.rule_based, bo = r.baseline.policies.optimized
  const diff = r.result.optimized_minus_rule_based ?? {}
  const all = [so, sr, bo].map((p) => p.readiness_mean.p5)
  const lo = Math.max(0, Math.floor((Math.min(...all, 0.8) - 0.03) * 20) / 20)
  const dr = diff.readiness_mean
  const sig = dr && dr.ci95 != null && Math.abs(dr.mean) > dr.ci95
  const change = r.recommended_minus_baseline.readiness_mean * 100
  return (
    <div className="result">
      <p className="panel-title">Fleet readiness over one year. Dot: mean, bar: 5 to 95 % of {r.result.replications} replications</p>
      <div className="dist">
        <div className="dist-axis"><span /><div>
          <span style={{ '--x': 0 } as React.CSSProperties}>{pct(lo)}</span>
          <span style={{ '--x': ((0.8 - lo) / (1 - lo)) * 100 } as React.CSSProperties}>80 % demand</span>
          <span style={{ '--x': 100 } as React.CSSProperties}>100 %</span>
        </div><span /></div>
        <DistRow label="Normal, optimized" s={bo.readiness_mean} lo={lo} goal={0.8} />
        <DistRow label="Scenario, optimized" s={so.readiness_mean} lo={lo} goal={0.8} />
        <DistRow label="Scenario, rule-based" s={sr.readiness_mean} lo={lo} goal={0.8} />
      </div>
      <p className="verdict">
        Under this scenario readiness {change < 0 ? 'falls' : 'rises'} <span className="measured">{num(Math.abs(change), 1)}</span> points
        to <span className="measured">{pct(so.readiness_mean.mean, 1)}</span>.{' '}
        {dr && (sig
          ? <>Optimized vs rule-based: <span className="measured">{signed(dr.mean * 100, 1)} ± {num((dr.ci95 ?? 0) * 100, 1)}</span> points, a clear difference.</>
          : <>Optimized and rule-based are not clearly different here (<span className="measured">{signed(dr.mean * 100, 1)} ± {num((dr.ci95 ?? 0) * 100, 1)}</span> points).</>)}
      </p>
      <div className="table-wrap">
        <table className="data">
          <thead><tr><th>Indicator</th><th className="r">Normal</th><th className="r">Scenario</th><th className="r">Change</th><th className="r">Optimized − rule, 95 % CI</th></tr></thead>
          <tbody>
            {ROWS.map((k) => {
              const x = diff[k.key]
              return (
                <tr key={k.key}>
                  <td>{k.label}</td>
                  <td className="measured">{k.fmt(bo[k.key].mean)}</td>
                  <td className="measured">{k.fmt(so[k.key].mean)}</td>
                  <td className="measured">{k.d(r.recommended_minus_baseline[k.key])}</td>
                  <td className="measured">{x ? `${k.d(x.mean)} ± ${k.d(x.ci95 ?? 0).slice(1)}` : ''}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="footnote">Normal and Scenario use the recommended (optimized) policy. Saved as scenario #{r.scenario_id}; it also appears in the Power BI report.</p>
    </div>
  )
}

function StockInvestment() {
  const [factor, setFactor] = useState(1)
  const { data, error } = useApi<{ rows: StockRow[]; note: string }>(`/analysis/stock-investment?lead_time_factor=${factor}`)
  const series = (pol: string) => (data?.rows ?? []).filter((r) => r.policy === pol).sort((a, b) => a.service_level - b.service_level)
  const opt = series('optimized'), rule = series('rule_based')
  return (
    <section className="lab-section">
      <div className="screen-head">
        <h2>Stock investment against readiness</h2>
        <p>How much kit stock buys how much readiness, by stock service level. 30 replications per point.</p>
      </div>
      <div className="segmented" role="group" aria-label="Kit lead time">
        <button type="button" className="btn" aria-pressed={factor === 1} onClick={() => setFactor(1)}>Normal lead times</button>
        <button type="button" className="btn" aria-pressed={factor === 2} onClick={() => setFactor(2)}>Lead times ×2</button>
      </div>
      {error && <ErrorBox error={error} />}
      {!data && !error && <Skeleton rows={4} />}
      {data && (
        <div className="panels lab-chart">
          <div>
            <XYChart height={260} label="Readiness against kit stock investment for both policies"
              lines={[{ data: rule.map((r) => ({ x: r.stock_investment, y: r.readiness_mean })), className: 'line line--muted' },
                { data: opt.map((r) => ({ x: r.stock_investment, y: r.readiness_mean })) }]}
              points={[...rule.map((r) => ({ x: r.stock_investment, y: r.readiness_mean, className: 'pt pt--muted' })),
                ...opt.map((r) => ({ x: r.stock_investment, y: r.readiness_mean, label: pct(r.service_level) }))]}
              yFormat={(v) => `${num(v * 100, 1)} %`} xFormat={(v) => num(v, 0)} yTicks={5} />
            <div className="legend">
              <span><i className="lg lg--line" />Optimized, labelled by service level</span>
              <span><i className="lg lg--line-muted" />Rule-based (reactive kit orders)</span>
            </div>
          </div>
          <div className="span2 table-wrap flat">
            <table className="data">
              <thead><tr><th>Service level</th><th className="r">Stock investment</th><th className="r">Readiness, optimized</th>
                <th className="r">Readiness, rule-based</th><th className="r">Kit wait, optimized</th><th className="r">Kit wait, rule-based</th></tr></thead>
              <tbody>
                {opt.map((o, i) => (
                  <tr key={o.service_level}>
                    <td>{pct(o.service_level)}</td>
                    <td className="measured">{num(o.stock_investment, 1)}</td>
                    <td className="measured">{pct(o.readiness_mean, 1)}</td>
                    <td className="measured">{rule[i] ? pct(rule[i].readiness_mean, 1) : ''}</td>
                    <td className="measured">{num(o.kit_wait_mean, 1)} d</td>
                    <td className="measured">{rule[i] ? `${num(rule[i].kit_wait_mean, 1)} d` : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div>
            <p className="panel-title">Reading the chart</p>
            <p className="note-text">Horizontal axis: value of the kit base stock (Σ stock × kit cost, relative units). It is shown next to cost, not added to it.</p>
            <p className="note-text">The vertical axis is zoomed: the whole range is about {num((Math.max(...[...opt, ...rule].map((r) => r.readiness_mean)) - Math.min(...[...opt, ...rule].map((r) => r.readiness_mean))) * 100, 1)} points, so the table below gives the exact values.</p>
            <p className="note-text">Ordering kits for the predicted fault before removal reaches a given readiness with a lower service level, so with less stock.</p>
          </div>
        </div>
      )}
    </section>
  )
}

export default function ScenarioLab() {
  const params = useApi<{ parameters: Param[]; replications: number }>('/scenarios/parameters')
  const [values, setValues] = useState<Record<string, number>>({})
  const [run, setRun] = useState<{ busy: boolean; result?: ScenarioRun; error?: string }>({ busy: false })
  const ps = params.data?.parameters ?? []
  const val = (p: Param) => values[p.key] ?? p.default
  const overrides = Object.fromEntries(ps.filter((p) => val(p) !== p.default).map((p) => [p.key, val(p)]))
  const set = (k: string, v: number) => setValues((s) => ({ ...s, [k]: v }))

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setRun({ busy: true })
    try {
      const name = Object.entries(overrides).map(([k, v]) => `${k.split('.').pop()}=${v}`).join(',').slice(0, 40) || 'baseline'
      setRun({ busy: false, result: await postScenario(name, overrides) })
    } catch (err) {
      setRun({ busy: false, error: (err as Error).message })
    }
  }

  const field = (p: Param, range: boolean) => (
    <div className="field" key={p.key}>
      <label htmlFor={p.key}>{p.label}</label>
      {range
        ? <input id={p.key} type="range" min={p.min} max={p.max} step={p.step} value={val(p)} onChange={(e) => set(p.key, Number(e.target.value))} />
        : <input id={p.key} type="number" min={p.min} max={p.max} step={p.step} value={val(p)} onChange={(e) => set(p.key, Number(e.target.value))} />}
      {range && <output htmlFor={p.key}>{fmtParam(p, val(p))}{val(p) === p.default ? ', default' : ''}</output>}
    </div>
  )

  return (
    <section className="screen">
      <div className="screen-head">
        <h1>Scenario lab</h1>
        <p>Change the operating conditions and compare one year of readiness under both policies, on the same random seeds.</p>
      </div>
      {params.error && <ErrorBox error={params.error} />}
      {!params.data && !params.error && <Skeleton rows={4} />}
      {params.data && (
        <div className="panels lab">
          <form onSubmit={submit}>
            {ps.filter((p) => MAIN.includes(p.key)).map((p) => field(p, true))}
            <details className="more">
              <summary>More parameters ({ps.length - MAIN.length})</summary>
              {ps.filter((p) => !MAIN.includes(p.key)).map((p) => field(p, false))}
            </details>
            <div className="form-actions">
              <button className="btn btn--primary" type="submit" disabled={run.busy}>
                {run.busy ? 'Running…' : `Run ${params.data.replications} replications`}
              </button>
              <button className="btn" type="button" disabled={run.busy || Object.keys(values).length === 0} onClick={() => setValues({})}>Reset values</button>
            </div>
            <p className="hint">{Object.keys(overrides).length} change{Object.keys(overrides).length === 1 ? '' : 's'} from normal. A run takes about 5 to 10 seconds.</p>
          </form>
          <div aria-live="polite">
            {run.busy && <><p className="panel-title">Running {params.data.replications} replications for each policy…</p><Skeleton rows={4} /></>}
            {!run.busy && run.error && <div className="empty" role="alert"><strong>Scenario rejected</strong>{run.error}</div>}
            {!run.busy && run.result && <Result r={run.result} />}
            {!run.busy && !run.result && !run.error && (
              <div className="empty"><strong>No scenario run yet</strong>Try a flight tempo of 1.3× with lead times of 2×, then run.</div>
            )}
          </div>
        </div>
      )}
      <StockInvestment />
    </section>
  )
}
