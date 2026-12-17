// Günlük brifing: planlama ekibinin sabah toplantısı için tek sayfa (A4 dikey). Mevcut API uçlarını okur,
// hiçbir şeyi değiştirmez. ?print=1 ile açılınca veri gelince yazdırma penceresi kendiliğinden açılır (PDF olarak kaydet).
import { useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useApi, type Alerts, type EngineList, type FleetSummary, type Parts, type WorkOrderList } from '../api'
import { useLang } from '../i18n/lang'
import { alertText, baseName, diagnosisText, num, pct, useDay } from '../lib'
import { RiskChip, Skeleton } from '../ui'
import { KitStatus } from './Parts'

const MAX_ENGINES = 8

export default function Briefing() {
  const [day] = useDay()
  const { t, lang } = useLang()
  const [params] = useSearchParams()
  const { data: f } = useApi<FleetSummary>(`/fleet/summary?day=${day}`)
  const { data: al } = useApi<Alerts>(`/alerts?day=${day}`)
  const { data: en } = useApi<EngineList>(`/engines?day=${day}`)
  const { data: wo } = useApi<WorkOrderList>(`/work-orders?day=${day}`)
  const { data: pa } = useApi<Parts>(`/parts?day=${day}`)
  const ready = !!(f && al && en && wo && pa)

  // veri gelince bir kez yazdır (yeni sekmede açılır; uygulama sekmesi yerinde kalır)
  const auto = params.get('print') === '1'
  useEffect(() => {
    if (!ready || !auto) return
    const id = window.setTimeout(() => window.print(), 400)
    return () => window.clearTimeout(id)
  }, [ready, auto])

  if (!ready) return <section className="screen briefing"><Skeleton rows={8} /></section>
  const risky = en.engines.filter((e) => e.risk === 'Critical' || e.risk === 'Warning').slice(0, MAX_ENGINES)
  const active = wo.work_orders.filter((w) => w.status === 'open' || w.status === 'assigned')
  const below = f.bases.filter((b) => b.below_demand)
  const printed = new Date().toLocaleString(lang === 'tr' ? 'tr-TR' : 'en-GB', { dateStyle: 'medium', timeStyle: 'short' })

  return (
    <section className="screen briefing">
      <header className="brief-head">
        <img src="/brand/nabiz-mark-light.svg" alt="" className="print-only" />
        <img src="/brand/nabiz-mark-dark.svg" alt="" className="no-print" />
        <div>
          <h1>{t('br.title')}</h1>
          <p>{t('br.sub', { day: f.day, printed })}</p>
        </div>
        <button type="button" className="btn btn--primary no-print" onClick={() => window.print()}>{t('br.print')}</button>
      </header>

      <p className="screen-sum">{below.length
        ? t('br.sum_below', { mc: pct(f.fleet.readiness), n: below.length, list: below.map((b) => baseName(b.base_id)).join(', ') })
        : t('br.sum_ok', { mc: pct(f.fleet.readiness) })}</p>

      <div className="brief-grid">
        <section>
          <h2 className="panel-title">{t('br.mc')}</h2>
          <table className="brief-table">
            <thead><tr><th>{t('br.col_base')}</th><th className="r">{t('br.col_mc')}</th><th className="r">{t('br.col_ready')}</th><th className="r">NMCM</th><th className="r">NMCS</th></tr></thead>
            <tbody>
              {f.bases.map((b) => (
                <tr key={b.base_id} className={b.below_demand ? 'is-below' : undefined}>
                  <td>{baseName(b.base_id)}</td><td className="r measured">{pct(b.readiness)}</td>
                  <td className="r measured">{b.ready} / {b.assigned}</td><td className="r measured">{b.nmcm}</td><td className="r measured">{b.nmcs}</td>
                </tr>
              ))}
              <tr className="brief-total"><td>{t('br.fleet')}</td><td className="r measured">{pct(f.fleet.readiness)}</td>
                <td className="r measured">{f.fleet.ready} / {f.fleet.assigned}</td><td className="r measured">{f.fleet.nmcm}</td><td className="r measured">{f.fleet.nmcs}</td></tr>
            </tbody>
          </table>
        </section>

        <section>
          <h2 className="panel-title">{t('alert.title')}</h2>
          {al.alerts.length === 0 ? <p>{t('alert.none')}</p> : (
            <ul className="brief-alerts">{al.alerts.map((a) => <li key={a.code} className={`alert--s${a.severity}`}>{alertText(a)}</li>)}</ul>
          )}
        </section>
      </div>

      <section>
        <h2 className="panel-title">{t('br.engines', { n: risky.length })}</h2>
        {risky.length === 0 ? <p>{t('br.no_engines')}</p> : (
          <table className="brief-table">
            <thead><tr><th>{t('common.engine')}</th><th>{t('br.col_where')}</th><th>{t('common.risk')}</th><th className="r">{t('br.col_fc')}</th>
              <th className="r">{t('br.col_days')}</th><th>{t('br.col_fault')}</th><th className="r">{t('br.col_removal')}</th><th>{t('br.col_kits')}</th></tr></thead>
            <tbody>
              {risky.map((e) => (
                <tr key={e.engine_id}>
                  <td className="measured">{e.serial}</td><td>{baseName(e.base_id)}{e.aircraft_id && <>, <span className="nowrap">{e.aircraft_id}</span></>}</td>
                  <td>{e.risk && <RiskChip risk={e.risk} />}</td>
                  <td className="r measured">{num(e.rul_low, 0)}</td><td className="r measured">{num(e.days_left, 0)}</td>
                  <td>{diagnosisText(e.diagnosis.status, e.diagnosis.predicted_mode)}</td>
                  <td className="r">{e.planned_removal_day != null ? <span className="measured">{e.planned_removal_day}</span> : t('br.none')}</td>
                  <td>{e.parts_risk_kits.length ? e.parts_risk_kits.join(', ') : t('br.kits_ok')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <div className="brief-grid">
        <section>
          <h2 className="panel-title">{t('br.wo', { open: wo.counts.open, assigned: wo.counts.assigned })}</h2>
          {active.length === 0 ? <p>{t('br.no_wo')}</p> : (
            <table className="brief-table">
              <thead><tr><th>{t('br.col_wo')}</th><th>{t('common.engine')}</th><th>{t('common.status')}</th><th className="r">{t('br.col_planned')}</th></tr></thead>
              <tbody>
                {active.map((w) => (
                  <tr key={w.work_order_id}><td className="measured">WO-{w.work_order_id}</td><td className="measured">{w.serial}</td>
                    <td>{t(`wo.st.${w.status}`)}</td><td className="r measured">{w.assigned_day ?? w.planned_day ?? '–'}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <section>
          <h2 className="panel-title">{t('br.kits')}</h2>
          <table className="brief-table">
            <thead><tr><th>{t('pa.col_kit')}</th><th className="r">{t('pa.col_on_hand')}</th><th className="r">{t('pa.col_on_order')}</th><th>{t('common.status')}</th></tr></thead>
            <tbody>
              {pa.kits.map((k) => (
                <tr key={k.kit_id}><td>{k.kit_id}</td><td className="r measured">{k.on_hand}</td><td className="r measured">{k.in_transit}</td><td><KitStatus k={k} /></td></tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>

      <p className="footnote">{t('br.foot')}</p>
    </section>
  )
}
