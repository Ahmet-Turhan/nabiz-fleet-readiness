// Ekran 5: "ne olursa" senaryosu (iki politika, aynı seed'ler) + hizmet seviyesine göre stok yatırımı ve hazırlık
import { useState } from 'react'
import { ApiError, postScenario, useApi, type Param, type ShockOptions, type SavedScenario, type ScenarioCompare, type ScenarioRun, type Stat, type StockRow } from '../api'
import XYChart from '../components/XYChart'
import { ErrorBox, InfoTip, Skeleton, Term, type GlossKey } from '../ui'
import { maybe, rich, translate, useLang } from '../i18n/lang'
import type { Key } from '../i18n/messages'
import { errorText, num, paramLabel, pct, signed } from '../lib'
import { bottleneck } from '../summary'
import ShockLab from '../components/ShockLab'


const MAIN = ['tempo_factor', 'lead_time_factor', 'kit_service_level']
// parametre etiketinde sözlük açıklaması olanlar (anahtarın son parçasına göre)
const PARAM_TERM: Record<string, GlossKey> = { lead_time_factor: 'gl.lead_time', kit_service_level: 'gl.service_level', required_ready_fraction: 'gl.demand', engine_change_bays: 'gl.bay', spare_engines: 'gl.spare' }

function fmtParam(p: Param, v: number) {
  if (p.key === 'kit_service_level' || p.key.endsWith('required_ready_fraction')) return pct(v)
  if (p.unit === '×') return `${num(v, 1)}×`
  const digits = (String(p.step).split('.')[1] ?? '').length
  return `${num(v, digits)}${p.unit === 'days' ? ` ${translate('unit.days')}` : p.unit ? ` ${p.unit}` : ''}`
}


function DistRow({ label, s, lo, goal, rule }: { label: string; s: Stat; lo: number; goal: number; rule?: boolean }) {
  const at = (v: number) => ((v - lo) / (1 - lo)) * 100
  return (
    <div className={`dist-row${rule ? ' dist-row--rule' : ''}`}>
      <span>{label}</span>
      <div className="dist-track" style={{ '--goal': at(goal) } as React.CSSProperties}>
        <span className="dist-range" style={{ '--a': at(s.p5), '--b': Math.max(at(s.p95), at(s.p5) + 0.5) } as React.CSSProperties} />
        <span className="dist-mean" style={{ '--m': at(s.mean) } as React.CSSProperties} />
      </div>
      <span className="measured">{pct(s.mean, 1)}</span>
    </div>
  )
}

const ROWS: { key: string; label: Key; gl?: GlossKey; fmt: (v: number) => string; d: (v: number) => string; up: boolean }[] = [
  { key: 'readiness_mean', label: 'sc.k_readiness', gl: 'gl.mc', fmt: (v) => pct(v, 1), d: (v) => translate('unit.pts', { n: signed(v * 100, 1) }), up: true },
  { key: 'shortfall_days', label: 'sc.k_shortfall', gl: 'gl.demand', fmt: (v) => num(v, 1), d: (v) => signed(v, 1), up: false },
  { key: 'unscheduled_removals', label: 'sc.k_unscheduled', gl: 'gl.unscheduled', fmt: (v) => num(v, 1), d: (v) => signed(v, 1), up: false },
  { key: 'nmcm_days', label: 'sc.k_nmcm', gl: 'gl.nmcm', fmt: (v) => num(v, 0), d: (v) => signed(v, 0), up: false },
  { key: 'nmcs_days', label: 'sc.k_nmcs', gl: 'gl.nmcs', fmt: (v) => num(v, 0), d: (v) => signed(v, 0), up: false },
  { key: 'kit_wait_mean', label: 'kpi.kit_wait', gl: 'gl.kit_wait', fmt: (v) => num(v, 1), d: (v) => signed(v, 1), up: false },
  { key: 'total_cost', label: 'sc.k_cost', fmt: (v) => num(v, 0), d: (v) => signed(v, 1), up: false },
]

function Result({ r }: { r: ScenarioRun }) {
  const { t } = useLang()
  const so = r.result.policies.optimized, sr = r.result.policies.rule_based, bo = r.baseline.policies.optimized
  const diff = r.result.optimized_minus_rule_based ?? {}
  const all = [so, sr, bo].map((p) => p.readiness_mean.p5)
  const lo = Math.max(0, Math.floor((Math.min(...all, 0.8) - 0.03) * 20) / 20)
  const dr = diff.readiness_mean
  const sig = dr && dr.ci95 != null && Math.abs(dr.mean) > dr.ci95
  const change = r.recommended_minus_baseline.readiness_mean * 100
  return (
    <div className="result">
      <p className="verdict screen-sum">
        {rich('sc.verdict', {
          dir: t(change < 0 ? 'sc.falls' : 'sc.rises'),
          n: <span className="measured">{num(Math.abs(change), 1)}</span>,
          pct: <span className="measured">{pct(so.readiness_mean.mean, 1)}</span>,
        })}{' '}
        {dr && rich(sig ? 'sc.sig' : 'sc.nosig', { d: <span className="measured">{signed(dr.mean * 100, 1)} ± {num((dr.ci95 ?? 0) * 100, 1)}</span> })}
        {so.readiness_mean.p10 != null && <>{' '}{rich('sc.p10', { pct: <span className="measured">{pct(so.readiness_mean.p10, 1)}</span> })}</>}
      </p>
      {so.nmcm_days && so.nmcs_days && (
        <p className="bottleneck">{bottleneck({ nmcm: so.nmcm_days.mean, nmcs: so.nmcs_days.mean }, (v) => pct(v), t)}</p>
      )}
      <p className="panel-title">{t('sc.dist', { n: r.result.replications })}<InfoTip k="gl.read_dist" /></p>
      <div className="dist">
        <div className="dist-axis"><span /><div>
          <span style={{ '--x': 0 } as React.CSSProperties}>{pct(lo)}</span>
          <span style={{ '--x': ((0.8 - lo) / (1 - lo)) * 100 } as React.CSSProperties}>{t('common.demand', { pct: pct(0.8) })}</span>
          <span style={{ '--x': 100 } as React.CSSProperties}>{pct(1)}</span>
        </div><span /></div>
        <DistRow label={t('sc.normal_opt')} s={bo.readiness_mean} lo={lo} goal={0.8} />
        <DistRow label={t('sc.scen_opt')} s={so.readiness_mean} lo={lo} goal={0.8} />
        <DistRow label={t('sc.scen_rule')} s={sr.readiness_mean} lo={lo} goal={0.8} rule />
      </div>
      <div className="table-wrap">
        <table className="data">
          <thead><tr><th>{t('common.indicator')}</th><th className="r">{t('sc.col_normal')}</th><th className="r">{t('sc.col_scenario')}</th><th className="r">{t('sc.col_change')}</th><th className="r"><Term k="gl.ci95">{t('sc.col_diff')}</Term></th></tr></thead>
          <tbody>
            {ROWS.filter((k) => k.key in so && k.key in bo).map((k) => {
              const x = diff[k.key]
              return (
                <tr key={k.key}>
                  <td>{k.gl ? <Term k={k.gl}>{t(k.label)}</Term> : t(k.label)}</td>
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
      <p className="footnote">{t('sc.saved', { id: r.scenario_id })}</p>
    </div>
  )
}

/** Kayıtlı senaryo adı: rapor senaryoları çevrilir, kullanıcı senaryoları "ad-ekXXXX" son eki olmadan gösterilir. */
function scenarioName(name: string) {
  return maybe(`scn.${name}`, name.replace(/-[0-9a-f]{6}$/, ''))
}

const CMP_ROWS: { key: string; label: Key; gl?: GlossKey; v: (s: Record<string, Stat>) => number | undefined; fmt: (v: number) => string }[] = [
  { key: 'mc', label: 'sc.k_readiness', gl: 'gl.mc', v: (s) => s.readiness_mean.mean, fmt: (v) => pct(v, 1) },
  { key: 'p10', label: 'cmp.k_p10', v: (s) => s.readiness_mean.p10, fmt: (v) => pct(v, 1) },
  { key: 'short', label: 'sc.k_shortfall', gl: 'gl.demand', v: (s) => s.shortfall_days.mean, fmt: (v) => num(v, 1) },
  { key: 'uns', label: 'sc.k_unscheduled', gl: 'gl.unscheduled', v: (s) => s.unscheduled_removals.mean, fmt: (v) => num(v, 1) },
  { key: 'kit', label: 'kpi.kit_wait', gl: 'gl.kit_wait', v: (s) => s.kit_wait_mean.mean, fmt: (v) => num(v, 1) },
  { key: 'cost', label: 'sc.k_cost', v: (s) => s.total_cost.mean, fmt: (v) => num(v, 0) },
]

/** 2-4 kayıtlı senaryoyu yan yana gösterir (önerilen politika). refresh: yeni koşudan sonra listeyi yeniler. */
function Compare({ refresh, params }: { refresh: number; params: Param[] }) {
  const { t } = useLang()
  const list = useApi<{ scenarios: SavedScenario[] }>(`/scenarios${refresh ? `?after=${refresh}` : ''}`)
  const saved = list.data?.scenarios ?? []
  const [picked, setPicked] = useState<number[] | null>(null)
  const ids = picked ?? saved.slice(0, 3).map((s) => s.scenario_id)
  const ok = ids.length >= 2 && ids.length <= 4
  const cmp = useApi<ScenarioCompare>(ok ? `/scenarios/compare?${ids.map((i) => `ids=${i}`).join('&')}` : '')
  const toggle = (id: number) => setPicked(ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id])
  const byKey = Object.fromEntries(params.map((p) => [p.key, p]))
  const changes = (o: Record<string, number>) => Object.entries(o).map(([k, v]) => `${paramLabel(k)} ${byKey[k] ? fmtParam(byKey[k], v) : num(v, 2)}`).join('; ') || t('cmp.normal')
  const cols = ok ? cmp.data?.scenarios.filter((s) => ids.includes(s.scenario_id)) : undefined
  return (
    <section className="lab-section">
      <div className="screen-head">
        <h2>{t('cmp.title')}</h2>
        <p>{t('cmp.lead')}</p>
      </div>
      {list.error && <ErrorBox error={list.error} />}
      {saved.length > 0 && (
        <fieldset className="cmp-pick">
          <legend>{t('cmp.pick')}</legend>
          {saved.map((s) => (
            <label key={s.scenario_id} className="chip-check">
              <input type="checkbox" checked={ids.includes(s.scenario_id)} disabled={!ids.includes(s.scenario_id) && ids.length >= 4}
                onChange={() => toggle(s.scenario_id)} />
              {scenarioName(s.name)} <span className="measured">#{s.scenario_id}</span>
            </label>
          ))}
          <p className="hint">{ids.length < 2 ? t('cmp.need') : ids.length >= 4 ? t('cmp.max') : ''}</p>
        </fieldset>
      )}
      {ok && cmp.error && <ErrorBox error={cmp.error} />}
      {ok && !cols && !cmp.error && <Skeleton rows={4} />}
      {cols && (
        <div className="table-wrap">
          <table className="data cmp-table">
            <thead><tr><th>{t('common.indicator')}</th>{cols.map((c) => <th key={c.scenario_id} className="r">{scenarioName(c.name)}</th>)}</tr></thead>
            <tbody>
              {CMP_ROWS.map((row) => (
                <tr key={row.key}>
                  <td>{row.gl ? <Term k={row.gl}>{t(row.label)}</Term> : t(row.label)}</td>
                  {cols.map((c) => { const v = row.v(c.result.policies.optimized); return <td key={c.scenario_id} className="measured">{v == null ? '' : row.fmt(v)}</td> })}
                </tr>
              ))}
              <tr>
                <td><Term k="gl.ci95">{t('cmp.k_gain')}</Term></td>
                {cols.map((c) => { const d = c.result.optimized_minus_rule_based?.readiness_mean; return <td key={c.scenario_id} className="measured">{d ? `${translate('unit.pts', { n: signed(d.mean * 100, 1) })} ± ${num((d.ci95 ?? 0) * 100, 1)}` : ''}</td> })}
              </tr>
              <tr><td>{t('cmp.k_reps')}</td>{cols.map((c) => <td key={c.scenario_id} className="measured">{c.result.replications}</td>)}</tr>
              <tr className="cmp-changes"><td>{t('cmp.changes')}</td>{cols.map((c) => <td key={c.scenario_id}>{changes(c.overrides)}</td>)}</tr>
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function StockInvestment({ target }: { target?: number }) {
  const { t } = useLang()
  const [factor, setFactor] = useState(1)
  const { data, error } = useApi<{ rows: StockRow[]; note: string }>(`/analysis/stock-investment?lead_time_factor=${factor}`)
  const series = (pol: string) => (data?.rows ?? []).filter((r) => r.policy === pol).sort((a, b) => a.service_level - b.service_level)
  const opt = series('optimized'), rule = series('rule_based')
  return (
    <section className="lab-section">
      <div className="screen-head">
        <h2>{t('si.title')}<InfoTip k="gl.read_si" /></h2>
        <p>{t('si.lead')}</p>
      </div>
      <div className="segmented" role="group" aria-label={t('si.group')}>
        <button type="button" className="btn" aria-pressed={factor === 1} onClick={() => setFactor(1)}>{t('si.normal')}</button>
        <button type="button" className="btn" aria-pressed={factor === 2} onClick={() => setFactor(2)}>{t('si.double')}</button>
      </div>
      {error && <ErrorBox error={error} />}
      {!data && !error && <Skeleton rows={4} />}
      {data && (
        <div className="panels lab-chart">
          <div>
            <XYChart height={260} label={t('si.chart')}
              lines={[{ data: rule.map((r) => ({ x: r.stock_investment, y: r.readiness_mean })), className: 'line line--muted', name: t('si.lg_rule') },
                { data: opt.map((r) => ({ x: r.stock_investment, y: r.readiness_mean })), name: t('si.lg_opt') }]}
              xLabel={t('ax.investment')} yLabel={t('ax.mc')}
              points={[...rule.map((r) => ({ x: r.stock_investment, y: r.readiness_mean, className: 'pt pt--muted' })),
                ...opt.map((r) => ({ x: r.stock_investment, y: r.readiness_mean, label: pct(r.service_level),
                  className: r.service_level === target ? 'pt pt--target' : undefined }))]}
              vRules={opt.filter((r) => r.service_level === target).map((r) => ({ x: r.stock_investment, label: t('si.current', { pct: pct(r.service_level) }), className: 'rule rule--target' }))}
              yFormat={(v) => pct(v, 1)} xFormat={(v) => num(v, 0)} yTicks={5} />
            <div className="legend">
              <span><i className="lg lg--line" />{t('si.lg_opt')}</span>
              <span><i className="lg lg--line-muted" />{t('si.lg_rule')}</span>
            </div>
          </div>
          {/* okuma notları grafiğin yanında, tablo altta tam genişlikte */}
          <div>
            <p className="panel-title">{t('si.reading')}</p>
            <p className="note-text">{t('si.n1')}</p>
            <p className="note-text">{t('si.n2', { n: num((Math.max(...[...opt, ...rule].map((r) => r.readiness_mean)) - Math.min(...[...opt, ...rule].map((r) => r.readiness_mean))) * 100, 1) })}</p>
            <p className="note-text">{t('si.n3')}</p>
          </div>
          <div className="span2 table-wrap flat">
            <table className="data">
              <thead><tr><th><Term k="gl.service_level">{t('si.col_level')}</Term></th><th className="r"><Term k="gl.stock_investment">{t('si.col_investment')}</Term></th><th className="r">{t('si.col_ready_opt')}</th>
                <th className="r">{t('si.col_ready_rule')}</th><th className="r">{t('si.col_wait_opt')}</th><th className="r">{t('si.col_wait_rule')}</th></tr></thead>
              <tbody>
                {opt.map((o, i) => (
                  <tr key={o.service_level} aria-current={o.service_level === target ? 'true' : undefined}>
                    <td>{pct(o.service_level)}{o.service_level === target && <span className="row-tag">{t('si.current_row')}</span>}</td>
                    <td className="measured">{num(o.stock_investment, 1)}</td>
                    <td className="measured">{pct(o.readiness_mean, 1)}</td>
                    <td className="measured">{rule[i] ? pct(rule[i].readiness_mean, 1) : ''}</td>
                    <td className="measured">{t('unit.d', { n: num(o.kit_wait_mean, 1) })}</td>
                    <td className="measured">{rule[i] ? t('unit.d', { n: num(rule[i].kit_wait_mean, 1) }) : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  )
}

export default function ScenarioLab() {
  const { t } = useLang()
  const params = useApi<{ parameters: Param[]; replications: number; shocks: ShockOptions }>('/scenarios/parameters')
  const [values, setValues] = useState<Record<string, number>>({})
  const [run, setRun] = useState<{ busy: boolean; result?: ScenarioRun; error?: ApiError }>({ busy: false })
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
      setRun({ busy: false, error: err instanceof ApiError ? err : new ApiError('http', String(err)) })
    }
  }

  const field = (p: Param, range: boolean) => (
    <div className="field" key={p.key}>
      <label htmlFor={p.key}>{PARAM_TERM[p.key.split('.').pop() ?? ''] ? <Term k={PARAM_TERM[p.key.split('.').pop() ?? '']}>{paramLabel(p.key, p.label)}</Term> : paramLabel(p.key, p.label)}</label>
      {range
        ? <input id={p.key} type="range" min={p.min} max={p.max} step={p.step} value={val(p)} onChange={(e) => set(p.key, Number(e.target.value))} />
        : <input id={p.key} type="number" min={p.min} max={p.max} step={p.step} value={val(p)} onChange={(e) => set(p.key, Number(e.target.value))} />}
      {range && <output htmlFor={p.key}>{fmtParam(p, val(p))}{val(p) === p.default ? t('sc.default') : ''}</output>}
    </div>
  )

  return (
    <section className="screen">
      <div className="screen-head">
        <h1>{t('nav.scenarios')}</h1>
        <p>{t('sc.lead')}</p>
      </div>
      {params.error && <ErrorBox error={params.error} />}
      {!params.data && !params.error && <Skeleton rows={4} />}
      {params.data && (
        <div className="panels lab">
          <form onSubmit={submit}>
            {ps.filter((p) => MAIN.includes(p.key)).map((p) => field(p, true))}
            <details className="more">
              <summary>{t('sc.more', { n: ps.length - MAIN.length })}</summary>
              {ps.filter((p) => !MAIN.includes(p.key)).map((p) => field(p, false))}
            </details>
            <div className="form-actions">
              <button className="btn btn--primary" type="submit" disabled={run.busy}>
                {run.busy ? t('sc.running') : t('sc.run', { n: params.data.replications })}
              </button>
              <button className="btn" type="button" disabled={run.busy || Object.keys(values).length === 0} onClick={() => setValues({})}>{t('sc.reset')}</button>
            </div>
            <p className="hint">{t('sc.changes', { n: Object.keys(overrides).length })}</p>
          </form>
          <div aria-live="polite">
            {run.busy && <><p className="panel-title">{t('sc.running_title', { n: params.data.replications })}</p><Skeleton rows={4} /></>}
            {!run.busy && run.error && <div className="empty" role="alert"><strong>{t('sc.rejected')}</strong>{errorText(run.error)}</div>}
            {!run.busy && run.result && <Result r={run.result} />}
            {!run.busy && !run.result && !run.error && (
              <div className="empty"><strong>{t('sc.none_title')}</strong>{t('sc.none_text')}</div>
            )}
          </div>
        </div>
      )}
      {params.data && <ShockLab options={params.data.shocks} replications={params.data.replications} />}
      <Compare refresh={run.result?.scenario_id ?? 0} params={ps} />
      <StockInvestment target={ps.find((p) => p.key === 'kit_service_level')?.default} />
    </section>
  )
}
