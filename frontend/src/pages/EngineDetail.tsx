// Ekran 2: tek motor. Güven aralıklı kalan ömür, sensör trendi, SHAP nedenleri, arıza teşhisi
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useApi, type EngineDetail as Detail, type EngineList } from '../api'
import XYChart from '../components/XYChart'
import { WorkOrderButton } from '../components/WorkOrderButton'
import { useActiveWorkOrders } from '../workorders'
import { DayLink, ErrorBox, InfoTip, RiskChip, Skeleton, Term } from '../ui'
import { rich, useLang } from '../i18n/lang'
import { engineSummary, drivers } from '../summary'
import { baseFull, baseName, diagnosisText, featureLabel, featureName, modeLabel, num, positionName, signed, statusLabel, trendLabel, useDay } from '../lib'

function Picker() {
  const [day] = useDay()
  const { t } = useLang()
  const list = useApi<EngineList>(`/engines?day=${day}`)
  return (
    <section className="screen">
      <div className="screen-head"><h1>{t('nav.engines')}</h1><p>{t('ed.pick')}</p></div>
      {list.error && <ErrorBox error={list.error} />}
      {!list.data && !list.error && <Skeleton rows={4} />}
      {list.data && (
        <ul className="picker">
          {list.data.engines.map((e) => (
            <li key={e.serial}>
              <DayLink to={`/engines/${e.serial}`}>
                <strong>{e.serial}</strong>
                <span>{baseName(e.base_id)}, {e.aircraft_id}</span>
                <RiskChip risk={e.risk} />
              </DayLink>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Bars({ rows, signedValues }: { rows: { key: string; label: string; value: number }[]; signedValues?: boolean }) {
  const max = Math.max(...rows.map((r) => Math.abs(r.value)), 1e-9)
  return (
    <div className="bars">
      {rows.map((r) => (
        <div className="bar-row" key={r.key}>
          <span>{r.label}</span>
          <span className={`bar${signedValues ? (r.value < 0 ? ' bar--down' : ' bar--up') : ''}`}>
            <i style={{ '--w': (Math.abs(r.value) / max) * 100 } as React.CSSProperties} />
          </span>
          <span className="measured">{signedValues ? signed(r.value) : num(r.value, 2)}</span>
        </div>
      ))}
    </div>
  )
}

export default function EngineDetail() {
  const { id } = useParams()
  if (!id) return <Picker />
  return <Engine id={id} />
}

function Engine({ id }: { id: string }) {
  const [day] = useDay()
  const { t, lang } = useLang()
  const { data: d, error, loading } = useApi<Detail>(`/engines/${encodeURIComponent(id)}?day=${day}`)
  const activeWo = useActiveWorkOrders(day)
  const sensors = d ? Object.keys(d.sensor_trends).filter((k) => k.startsWith('r_')) : []
  const [sensor, setSensor] = useState('')
  const active = sensors.includes(sensor) ? sensor : sensors[0]

  if (error) return <section className="screen"><ErrorBox error={error} /></section>
  if (!d) return <section className="screen"><Skeleton rows={6} /></section>

  const plan = d.planned_removal_day != null ? d.planned_removal_day - day : null
  const where = d.aircraft_id
    ? t('ed.where_installed', { base: baseFull(d.base_id), aircraft: d.aircraft_id, pos: positionName(d.position) })
    : t('ed.where_other', { base: baseFull(d.base_id), status: statusLabel(d.status).toLocaleLowerCase(lang) })
  const probs = Object.entries(d.diagnosis.probabilities).sort((a, b) => b[1] - a[1])
  const top = probs.slice(0, 3).map(([m, v]) => ({ key: m, label: modeLabel(m), value: v }))
  const rest = probs.slice(3).reduce((s, [, v]) => s + v, 0)
  const trend = active ? d.sensor_trends[active].map((v, i) => ({ x: i + 1, y: v })) : []

  return (
    <section className={`screen${loading ? ' is-stale' : ''}`}>
      <div className="screen-head">
        <h1>{t('ed.title', { id: d.serial })}</h1>
        <p>{t('ed.lead', { where, fc: d.source.flight_class })}</p>
      </div>
      <p className="screen-sum">
        {engineSummary({ loDays: d.days_left, status: d.status === 'installed' ? undefined : statusLabel(d.status),
          drivers: drivers(d.reasons.filter((r) => r.label_parts?.kind === 'sensor').map((r) => ({ name: featureName(r), shap: r.shap_flights }))) }, t)}
      </p>

      <div className="panels detail">
        <div>
          <p className="panel-title">{t('ed.rul_title')}</p>
          <p className="big-reading">{t('ed.big', { lo: num(d.rul_low, 0), hi: num(d.rul_high, 0) })} <em><Term k="gl.fc">{t('unit.fc')}</Term></em></p>
          <p className="measured cool">{t('ed.secondary', {
            flo: num(d.rul_low * d.hours_per_flight, 0), fhi: num(d.rul_high * d.hours_per_flight, 0),
            dlo: num(d.days_left, 0), dhi: num(d.days_high, 0) })}</p>
          <dl className="kv">
            <dt><Term k="gl.risk">{t('ed.risk_class')}</Term></dt><dd>{d.risk ? <RiskChip risk={d.risk} /> : t('ed.not_installed')}</dd>
            <dt>{t('common.status')}</dt><dd>{statusLabel(d.status)}</dd>
            {d.aircraft_id && <><dt>{t('wo.col_action')}</dt><dd><WorkOrderButton serial={d.serial} existing={activeWo[d.serial]} source="manual" /></dd></>}
            <dt>{t('ed.planned')}</dt><dd className="measured">{plan == null ? t('ed.not_planned') : plan <= 0 ? t('ed.today') : t('ed.in_days', { n: plan, day: d.planned_removal_day ?? '' })}</dd>
            <dt>{t('ed.flown')}</dt><dd className="measured">{d.flights_flown}</dd>
            <dt><Term k="gl.fh">{t('ed.fh')}</Term></dt><dd>{t('ed.fh_text', { h: num(d.hours_per_flight, 0) })}</dd>
            <dt><Term k="gl.interval">{t('ed.interval')}</Term></dt><dd>{t('ed.interval_text')}</dd>
            <dt>{t('ed.source')}</dt><dd>{t('ed.source_text', { subset: d.source.subset, unit: d.source.unit })}</dd>
          </dl>
        </div>
        <div>
          <p className="panel-title">{t('ed.rul_chart')}<InfoTip k="gl.read_rul" /></p>
          <XYChart label={t('ed.rul_chart_label')} height={210}
            bands={[{ data: d.rul_history.map((r) => ({ x: r.flight, lo: r.rul_low, hi: r.rul_high })), name: t('ax.interval') }]}
            lines={[{ data: d.rul_history.map((r) => ({ x: r.flight, y: r.rul_mid })), name: t('ax.median') },
              { data: d.rul_history.map((r) => ({ x: r.flight, y: r.rul_low })), className: 'line line--low', name: t('ax.bound') }]}
            xLabel={t('ax.flight')} yLabel={t('ax.rul')} tipX={(v) => t('ax.flight_n', { n: v })}
            xFormat={(v) => `${v}`} yFormat={(v) => num(v, 0)} />
          <div className="legend">
            <span><i className="lg lg--band" />{t('ax.interval')}</span>
            <span><i className="lg lg--line" />{t('ax.median')}</span>
            <span><i className="lg lg--low-line" />{t('ax.bound')}</span>
          </div>
          <p className="footnote">{t('ed.rul_note')}</p>
        </div>
        <div>
          <p className="panel-title">{t('ed.why')}<InfoTip k="gl.read_shap" /></p>
          <Bars signedValues rows={d.reasons.map((r) => ({ key: r.feature, label: featureLabel(r), value: r.shap_flights }))} />
          <p className="footnote">{t('ed.why_note')}</p>
        </div>
        <div>
          <p className="panel-title">{t('ed.diag')}<InfoTip k="gl.diag" /></p>
          <p className="diag-status">{diagnosisText(d.diagnosis.status, d.diagnosis.predicted_mode)}</p>
          <Bars rows={[...top, { key: 'other', label: t('ed.other_modes'), value: rest }]} />
          <p className="footnote">
            {d.diagnosis.status === 'no_clear_signature'
              ? t('ed.diag_none')
              : d.required_kits.length > 0 && <>{t('ed.needs_kits', { kits: d.required_kits.join(', ') })}{' '}
                {d.parts_risk_kits.length > 0
                  ? rich('ed.parts_out', { kits: <DayLink to="/parts">{d.parts_risk_kits.join(', ')}</DayLink> })
                  : t('ed.stock_ok')}</>}
          </p>
        </div>
        <div className="span2">
          <div className="panel-row">
            <p className="panel-title">{t('ed.trend')}<InfoTip k="gl.read_sensor" /></p>
            <label className="inline-field">
              <span className="visually-hidden">{t('ed.sensor')}</span>
              <select value={active} onChange={(e) => setSensor(e.target.value)}>
                {sensors.map((s) => <option key={s} value={s}>{trendLabel(s)}</option>)}
              </select>
            </label>
          </div>
          <XYChart label={t('ed.trend_label', { sensor: active ? trendLabel(active) : '' })} height={200} lines={[{ data: trend, name: active ? trendLabel(active) : '' }]}
            xLabel={t('ax.flight')} yLabel={t('ax.deviation')} tipX={(v) => t('ax.flight_n', { n: v })}
            hRules={[{ y: 0, label: t('ed.baseline'), className: 'rule' }]} yFormat={(v) => num(v, 2)} />
          <p className="footnote">{t('ed.trend_note')}</p>
        </div>
      </div>
    </section>
  )
}
