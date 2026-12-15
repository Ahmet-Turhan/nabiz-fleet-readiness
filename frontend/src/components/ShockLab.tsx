// Senaryo şokları (Faz 7, C3): tedarikçi sorunu, hangar kaybı, operasyon dalgası. Başlangıç, süre, şiddet ayarlanır;
// sonuç aynı seed'lerle normal senaryonun yanında günlük MC eğrisi ve tablo olarak gösterilir.
import { useState } from 'react'
import { ApiError, postShock, type ShockItem, type ShockKind, type ShockOptions, type ShockRun } from '../api'
import { useLang } from '../i18n/lang'
import type { Key } from '../i18n/messages'
import { baseName, errorText, num, pct, signed } from '../lib'
import { Skeleton } from '../ui'
import XYChart from './XYChart'

const KINDS: ShockKind[] = ['supplier', 'bay_loss', 'surge']
type Row = ShockItem & { on: boolean }

function defaults(o: ShockOptions): Record<ShockKind, Row> {
  const first = Object.keys(o.bays)[0]
  return {
    supplier: { on: true, kind: 'supplier', start: 60, duration: 90, severity: 2 },
    bay_loss: { on: false, kind: 'bay_loss', start: 60, duration: 30, severity: 1, base: first },
    surge: { on: false, kind: 'surge', start: 60, duration: 30, severity: 1.3, base: null },
  }
}

function Results({ r }: { r: ShockRun }) {
  const { t } = useLang()
  const s = r.summary
  const days = r.daily.base_mc.map((_, i) => i)
  const pts = (v: number[]) => days.map((d) => ({ x: d, y: v[d] }))
  const lo = Math.floor(Math.min(0.78, ...r.daily.shock_mc_p10) * 50) / 50
  const rows: [Key, keyof ShockRun['summary'], (v: number) => string, boolean][] = [
    ['sh.row_year', 'year_mc', (v) => pct(v, 1), true],
    ['sh.row_affected', 'affected_mc', (v) => pct(v, 1), true],
    ['sh.row_lowest', 'lowest_mc', (v) => pct(v, 1), true],
    ['sh.row_lost', 'lost_aircraft_days', (v) => num(v, 0), false],
    ['sh.row_nmcm', 'affected_nmcm_days', (v) => num(v, 0), false],
    ['sh.row_nmcs', 'affected_nmcs_days', (v) => num(v, 0), false],
    ['sh.row_unsched', 'unscheduled_removals', (v) => num(v, 1), false],
    ['sh.row_cost', 'total_cost', (v) => num(v, 0), false],
  ]
  const drop = (s.year_mc.base - s.year_mc.shock) * 100
  const supply = s.affected_nmcs_days.shock - s.affected_nmcs_days.base > s.affected_nmcm_days.shock - s.affected_nmcm_days.base
  return (
    <div className="shock-result">
      <p className="screen-sum">
        {r.affected.days === 0 ? t('sh.sum_none') : <>
          {t('sh.sum_year', { pts: num(drop, 1) })}{' '}
          {t(r.affected.recovered ? 'sh.sum_period' : 'sh.sum_period_open', { from: r.affected.start, to: r.affected.end, n: r.affected.days })}{' '}
          {t('sh.sum_low', { mc: pct(s.lowest_mc.shock, 1), day: s.lowest_mc.day })}{' '}
          {t(supply ? 'sh.sum_supply' : 'sh.sum_maint')}
        </>}
      </p>
      <XYChart height={220} label={t('sh.chart')}
        lines={[{ data: pts(r.daily.base_mc), className: 'line line--muted', name: t('sh.lg_base') },
          { data: pts(r.daily.shock_mc), name: t('sh.lg_shock') }]}
        bands={[{ data: days.map((d) => ({ x: d, lo: r.daily.shock_mc_p10[d], hi: r.daily.shock_mc[d] })), name: t('sh.lg_p10') }]}
        vRules={[{ x: r.shock_window.start, label: t('sh.rule_start'), className: 'rule' },
          { x: Math.min(r.shock_window.end, days.length - 1), label: t('sh.rule_end'), className: 'rule' }]}
        hRules={[{ y: 0.8, label: t('common.demand', { pct: pct(0.8) }), className: 'rule rule--goal' }]}
        yDomain={[lo, 1]} yFormat={(v) => pct(v)} xFormat={(v) => t('ov.tick', { n: v })}
        xLabel={t('ax.day')} tipX={(v) => t('unit.day_n', { n: v })} />
      <div className="legend">
        <span><i className="lg lg--line" />{t('sh.lg_shock')}</span>
        <span><i className="lg lg--line-muted" />{t('sh.lg_base')}</span>
        <span><i className="lg lg--band" />{t('sh.lg_p10')}</span>
      </div>
      <div className="table-wrap">
        <table className="data">
          <thead><tr><th>{t('common.indicator')}</th><th className="r">{t('sh.col_base')}</th><th className="r">{t('sh.col_shock')}</th><th className="r">{t('sh.col_diff')}</th></tr></thead>
          <tbody>
            {rows.map(([label, k, f, isPct]) => (
              <tr key={k}>
                <td>{t(label)}</td>
                <td className="measured">{f(s[k].base)}</td>
                <td className="measured">{f(s[k].shock)}</td>
                <td className="measured">{isPct ? t('sh.pts', { v: signed((s[k].shock - s[k].base) * 100, 1) }) : signed(s[k].shock - s[k].base, k === 'unscheduled_removals' ? 1 : 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="footnote">{t('sh.footnote', { n: r.replications, from: r.affected.start, to: r.affected.end })}</p>
    </div>
  )
}

export default function ShockLab({ options, replications }: { options: ShockOptions; replications: number }) {
  const { t } = useLang()
  const [rows, setRows] = useState(() => defaults(options))
  const [run, setRun] = useState<{ busy: boolean; result?: ShockRun; error?: ApiError }>({ busy: false })
  const on = KINDS.filter((k) => rows[k].on)
  const set = (k: ShockKind, patch: Partial<Row>) => setRows((r) => ({ ...r, [k]: { ...r[k], ...patch } }))

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setRun({ busy: true })
    try {
      const shocks: ShockItem[] = on.map((k) => ({ kind: k, start: rows[k].start, duration: rows[k].duration, severity: rows[k].severity, base: rows[k].base }))
      setRun({ busy: false, result: await postShock(shocks) })
    } catch (err) {
      setRun({ busy: false, error: err instanceof ApiError ? err : new ApiError('http', String(err)) })
    }
  }

  const range = (k: ShockKind): [number, number, number] =>
    k === 'bay_loss' ? [1, options.bays[rows.bay_loss.base ?? ''] ?? 1, 1] : [...options[k], 0.1]
  const sev = (k: ShockKind, v: number) => (k === 'bay_loss' ? t('sh.bays', { n: v }) : `×${num(v, 1)}`)

  return (
    <section className="shocks" aria-labelledby="sh-title">
      <h2 className="sub" id="sh-title">{t('sh.title')}</h2>
      <p className="note-text">{t('sh.lead')}</p>
      <div className="panels lab">
        <form onSubmit={submit} className="shock-form">
          {KINDS.map((k) => {
            const r = rows[k]
            const [lo, hi, step] = range(k)
            return (
              <fieldset key={k} className={`shock-row${r.on ? '' : ' is-off'}`}>
                <legend>
                  <label className="inline-check"><input type="checkbox" checked={r.on} onChange={(e) => set(k, { on: e.target.checked })} />
                    {t(`sh.kind.${k}` as Key)}</label>
                </legend>
                <p className="hint">{t(`sh.kind_hint.${k}` as Key)}</p>
                <div className="shock-fields">
                  <label className="inline-field">{t('sh.start')}
                    <input type="number" min={0} max={options.horizon_days} value={r.start} disabled={!r.on} onChange={(e) => set(k, { start: Number(e.target.value) })} />
                  </label>
                  <label className="inline-field">{t('sh.duration')}
                    <input type="number" min={1} max={options.horizon_days} value={r.duration} disabled={!r.on} onChange={(e) => set(k, { duration: Number(e.target.value) })} />
                  </label>
                  {k !== 'supplier' && (
                    <label className="inline-field">{t('common.base')}
                      <select value={r.base ?? ''} disabled={!r.on} onChange={(e) => set(k, { base: e.target.value || null, ...(k === 'bay_loss' ? { severity: 1 } : {}) })}>
                        {k === 'surge' && <option value="">{t('sh.all_bases')}</option>}
                        {Object.keys(options.bays).map((b) => <option key={b} value={b}>{baseName(b)}</option>)}
                      </select>
                    </label>
                  )}
                  <label className="inline-field shock-sev">{t(`sh.sev.${k}` as Key)}
                    <input type="range" min={lo} max={hi} step={step} value={r.severity} disabled={!r.on} onChange={(e) => set(k, { severity: Number(e.target.value) })} />
                    <output>{sev(k, r.severity)}</output>
                  </label>
                </div>
              </fieldset>
            )
          })}
          <div className="form-actions">
            <button className="btn btn--primary" type="submit" disabled={run.busy || on.length === 0}>
              {run.busy ? t('sc.running') : t('sh.run', { n: replications })}</button>
          </div>
        </form>
        <div aria-live="polite">
          {run.busy && <><p className="panel-title">{t('sh.running', { n: replications })}</p><Skeleton rows={4} /></>}
          {!run.busy && run.error && <div className="empty" role="alert"><strong>{t('sc.rejected')}</strong>{errorText(run.error)}</div>}
          {!run.busy && run.result && <Results r={run.result} />}
          {!run.busy && !run.result && !run.error && <div className="empty"><strong>{t('sh.none_title')}</strong>{t('sh.none_text')}</div>}
        </div>
      </div>
    </section>
  )
}
