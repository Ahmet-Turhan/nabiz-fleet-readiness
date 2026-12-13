// Ekran 2: tek motor. Güven aralıklı kalan ömür, sensör trendi, SHAP nedenleri, arıza teşhisi
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useApi, type EngineDetail as Detail, type EngineList } from '../api'
import XYChart from '../components/XYChart'
import { DayLink, ErrorBox, RiskChip, Skeleton } from '../ui'
import { SENSOR_LABEL, STATUS_LABEL, baseName, diagnosisText, modeLabel, num, positionName, signed, useDay } from '../lib'

function Picker() {
  const [day] = useDay()
  const list = useApi<EngineList>(`/engines?day=${day}`)
  return (
    <section className="screen">
      <div className="screen-head"><h1>Engine detail</h1><p>Pick an engine. Riskiest first.</p></div>
      {list.error && <ErrorBox error={list.error} />}
      {!list.data && !list.error && <Skeleton rows={4} />}
      {list.data && (
        <ul className="picker">
          {list.data.engines.map((e) => (
            <li key={e.engine_id}>
              <DayLink to={`/engines/${e.engine_id}`}>
                <strong>{e.engine_id}</strong>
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

function Bars({ rows, signedValues }: { rows: { label: string; value: number }[]; signedValues?: boolean }) {
  const max = Math.max(...rows.map((r) => Math.abs(r.value)), 1e-9)
  return (
    <div className="bars">
      {rows.map((r) => (
        <div className="bar-row" key={r.label}>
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
  const { data: d, error, loading } = useApi<Detail>(`/engines/${encodeURIComponent(id)}?day=${day}`)
  const sensors = d ? Object.keys(d.sensor_trends).filter((k) => k.startsWith('r_')) : []
  const [sensor, setSensor] = useState('')
  const active = sensors.includes(sensor) ? sensor : sensors[0]

  if (error) return <section className="screen"><ErrorBox error={error} /></section>
  if (!d) return <section className="screen"><Skeleton rows={6} /></section>

  const plan = d.planned_removal_day != null ? d.planned_removal_day - day : null
  const where = d.aircraft_id
    ? `${baseName(d.base_id)} Base, ${d.aircraft_id} ${positionName(d.position)} position`
    : `${baseName(d.base_id)} Base, ${STATUS_LABEL[d.status].toLowerCase()}`
  const probs = Object.entries(d.diagnosis.probabilities).sort((a, b) => b[1] - a[1])
  const top = probs.slice(0, 3).map(([m, v]) => ({ label: modeLabel(m), value: v }))
  const rest = probs.slice(3).reduce((s, [, v]) => s + v, 0)
  const trend = active ? d.sensor_trends[active].map((v, i) => ({ x: i + 1, y: v })) : []

  return (
    <section className={`screen${loading ? ' is-stale' : ''}`}>
      <div className="screen-head">
        <h1>Engine {d.engine_id}</h1>
        <p>{where}, flight class {d.source.flight_class}. Source: N-CMAPSS {d.source.subset} unit {d.source.unit}, simulated.</p>
      </div>

      <div className="panels detail">
        <div>
          <p className="panel-title">Remaining useful life, conservative bound first</p>
          <p className="big-reading">{num(d.days_left, 0)} to {num(d.days_high, 0)} <em>days</em></p>
          <p className="measured cool">{num(d.rul_low, 0)} to {num(d.rul_high, 0)} flights, median {num(d.rul_mid, 0)}</p>
          <dl className="kv">
            <dt>Risk class</dt><dd>{d.risk ? <RiskChip risk={d.risk} /> : 'not installed'}</dd>
            <dt>Status</dt><dd>{STATUS_LABEL[d.status]}</dd>
            <dt>Planned removal</dt><dd className="measured">{plan == null ? 'not planned' : plan <= 0 ? 'today' : `in ${plan} day${plan === 1 ? '' : 's'} (day ${d.planned_removal_day})`}</dd>
            <dt>Flights flown</dt><dd className="measured">{d.flights_flown}</dd>
            <dt>Interval</dt><dd>10th to 90th percentile; decisions use the lower bound</dd>
          </dl>
        </div>
        <div>
          <p className="panel-title">Remaining life prediction after each flight (flights)</p>
          <XYChart label="Predicted remaining life with 80 percent interval after each flight" height={210}
            bands={[{ data: d.rul_history.map((r) => ({ x: r.flight, lo: r.rul_low, hi: r.rul_high })) }]}
            lines={[{ data: d.rul_history.map((r) => ({ x: r.flight, y: r.rul_mid })) },
              { data: d.rul_history.map((r) => ({ x: r.flight, y: r.rul_low })), className: 'line line--low' }]}
            xFormat={(v) => `${v}`} yFormat={(v) => `${v}`} />
          <p className="footnote">Band: 80 % interval. Bright line: conservative bound. The interval narrows as the fault develops.</p>
        </div>
        <div>
          <p className="panel-title">Why: what moves the remaining life (SHAP, flights)</p>
          <Bars signedValues rows={d.reasons.map((r) => ({ label: r.label, value: r.shap_flights }))} />
          <p className="footnote">Red shortens the predicted life, green extends it. Values are this flight's model contributions.</p>
        </div>
        <div>
          <p className="panel-title">Diagnosis: predicted degraded module (from sensors)</p>
          <p className="diag-status">{diagnosisText(d.diagnosis.status, d.diagnosis.predicted_mode)}</p>
          <Bars rows={[...top, { label: 'Other modes', value: rest }]} />
          <p className="footnote">
            {d.diagnosis.status === 'no_clear_signature'
              ? 'Remaining life is still long, so the classifier has little to go on. Probabilities are shown for reference only.'
              : d.required_kits.length > 0 && <>Needs kits: {d.required_kits.join(', ')}.{' '}
                {d.parts_risk_kits.length > 0
                  ? <>Out of stock and lead time longer than the remaining life: <DayLink to="/parts">{d.parts_risk_kits.join(', ')}</DayLink>.</>
                  : 'Stock covers the removal.'}</>}
          </p>
        </div>
        <div className="span2">
          <div className="panel-row">
            <p className="panel-title">Sensor trend against the healthy baseline, per flight</p>
            <label className="inline-field">
              <span className="visually-hidden">Sensor</span>
              <select value={active} onChange={(e) => setSensor(e.target.value)}>
                {sensors.map((s) => <option key={s} value={s}>{SENSOR_LABEL[s] ?? s}</option>)}
              </select>
            </label>
          </div>
          <XYChart label={`${SENSOR_LABEL[active] ?? active} per flight`} height={200} lines={[{ data: trend }]}
            hRules={[{ y: 0, label: 'healthy baseline', className: 'rule' }]} yFormat={(v) => num(v, 2)} />
          <p className="footnote">Deviation from what a healthy engine reads at the same altitude, Mach and throttle (normalizer fitted on the first 10 flights).</p>
        </div>
      </div>
    </section>
  )
}
