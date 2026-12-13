// Ekran 1: filo özeti + hazırlık pisti (her motorun temkinli kalan ömür aralığı tek gün ekseninde)
import { useState } from 'react'
import { useApi, type EngineList, type EngineRow, type FleetSummary } from '../api'
import XYChart from '../components/XYChart'
import { DayLink, ErrorBox, RiskChip, Skeleton } from '../ui'
import { baseName, diagnosisText, positionName, useDay } from '../lib'

const AXIS = 60
const clamp = (v: number) => Math.max(0, Math.min(AXIS, v))

function BaseReading({ title, ready, assigned, readiness, required, below }: {
  title: string; ready: number; assigned: number; readiness: number; required: number; below?: boolean
}) {
  return (
    <div>
      <p className="panel-title">{title}</p>
      <p className={`reading${below ? ' reading--below' : ''}`}>{Math.round(readiness * 100)}<small> %</small></p>
      <div className="base-meta"><span>{below ? 'Below demand' : 'Ready'}</span><span className="measured">{ready} / {assigned}</span></div>
      <div className={`target${below ? ' target--below' : ''}`} style={{ '--v': readiness * 100, '--t': required * 100 } as React.CSSProperties}>
        <i /><b />
      </div>
    </div>
  )
}

function RunwayRow({ e, day }: { e: EngineRow; day: number }) {
  const plan = e.planned_removal_day != null ? e.planned_removal_day - day : null
  const lo = clamp(e.days_left), mid = clamp(e.days_mid), hi = clamp(e.days_high)
  const why = e.top_reasons ?? []
  // ikincil nedenler: sensör adı bazında tekrarsız, ilk nedenin sensörü hariç
  const short = (l: string) => l.split(/ deviation| variability/)[0]
  const others = [...new Set(why.slice(1).map((r) => short(r.label)))].filter((n) => !why[0] || n !== short(why[0].label)).slice(0, 2)
  const desc = `${e.days_left} to ${e.days_high} days${plan != null ? `, removal planned in ${plan} day${plan === 1 ? '' : 's'}` : ', not planned'}`
  return (
    <DayLink className="rw-row" to={`/engines/${e.engine_id}`}>
      <span className="rw-id"><strong>{e.engine_id}</strong><span>{diagnosisText(e.diagnosis.status, e.diagnosis.predicted_mode)}</span></span>
      <span className="rw-base">{baseName(e.base_id)}, {e.aircraft_id} {positionName(e.position)}</span>
      <div className="track" aria-label={desc}>
        <div className="band" style={{ '--lo': lo, '--mid': Math.max(lo, mid), '--hi': Math.max(hi, lo + 0.6) } as React.CSSProperties}><i /></div>
        {plan != null && plan >= 0 && plan <= AXIS && <span className="plan-mark" style={{ '--p': plan } as React.CSSProperties} />}
      </div>
      <span className="rw-why">
        {why[0] ? why[0].label.replace(', this flight', '') : 'Within healthy baseline'}
        <span>{others.length ? `also ${others.join(', ')}` : ' '}</span>
      </span>
      <span className="rw-flags">
        <RiskChip risk={e.risk} />
        {e.status === 'in_maintenance' && <span className="chip">In maintenance</span>}
        {e.status === 'failed' && <span className="chip chip--crit">Failed</span>}
        {e.parts_risk_kits.length > 0 && <span className="chip chip--parts">Parts risk</span>}
      </span>
    </DayLink>
  )
}

export default function Overview() {
  const [day] = useDay()
  const [base, setBase] = useState('')
  const [showNormal, setShowNormal] = useState(false)
  const summary = useApi<FleetSummary>(`/fleet/summary?day=${day}`)
  const list = useApi<EngineList>(`/engines?day=${day}${base ? `&base=${base}` : ''}`)
  const s = summary.data
  const engines = (list.data?.engines ?? []).filter((e) => showNormal || e.risk !== 'Normal')
  const critical = list.data?.engines.filter((e) => e.risk === 'Critical').length ?? 0
  const warning = list.data?.engines.filter((e) => e.risk === 'Warning').length ?? 0

  return (
    <section className="screen">
      <div className="screen-head">
        <h1>Fleet overview</h1>
        <p>Engine-related readiness against mission demand, and every engine on one day axis.</p>
      </div>

      {summary.error && <ErrorBox error={summary.error} />}
      {!s && !summary.error && <Skeleton rows={2} />}
      {s && (
        <div className={`panels bases${summary.loading ? ' is-stale' : ''}`}>
          <BaseReading title="Fleet" ready={s.fleet.ready} assigned={s.fleet.assigned} readiness={s.fleet.readiness}
            required={Math.max(...s.bases.map((b) => b.required))} />
          {s.bases.map((b) => (
            <BaseReading key={b.base_id} title={b.name} ready={b.ready} assigned={b.assigned} readiness={b.readiness}
              required={b.required} below={b.below_demand} />
          ))}
        </div>
      )}

      {s && s.readiness_trend.length > 1 && (
        <div className="trend-strip">
          <p className="panel-title">Fleet readiness, day 0 to {s.day}</p>
          <XYChart height={140} label={`Fleet readiness from day 0 to day ${s.day}`}
            lines={[{ data: s.readiness_trend.map((t) => ({ x: t.day, y: t.readiness })) }]}
            hRules={[{ y: 0.8, label: '80 % demand', className: 'rule rule--goal' }]}
            yDomain={[Math.min(0.6, ...s.readiness_trend.map((t) => t.readiness)), 1]}
            yFormat={(v) => `${Math.round(v * 100)} %`} xFormat={(v) => `d${v}`} />
        </div>
      )}

      <div className="runway-bar">
        <h2>
          {list.data ? <><span className="measured">{critical}</span> {critical === 1 ? 'engine needs' : 'engines need'} removal within 7 days, <span className="measured">{warning}</span> within 30</> : 'Engines at risk'}
        </h2>
        <div className="filters">
          <label className="inline-field">
            <span>Base</span>
            <select value={base} onChange={(ev) => setBase(ev.target.value)}>
              <option value="">All bases</option>
              <option value="TRN">Training</option>
              <option value="AIR">Airlift</option>
              <option value="PAT">Patrol</option>
            </select>
          </label>
          <label className="inline-check">
            <input type="checkbox" checked={showNormal} onChange={(ev) => setShowNormal(ev.target.checked)} />
            Show normal engines
          </label>
        </div>
      </div>

      {list.error && <ErrorBox error={list.error} />}
      {!list.data && !list.error && <Skeleton rows={5} />}
      {list.data && engines.length === 0 && (
        <div className="empty"><strong>No engine at risk</strong>Every installed engine has more than 30 days of conservative remaining life.</div>
      )}
      {list.data && engines.length > 0 && (
        <div className={`runway${list.loading ? ' is-stale' : ''}`} role="list" aria-label="Engine readiness runway">
          <div className="runway-head" aria-hidden="true">
            <span>Engine</span>
            <span>Base and position</span>
            <div className="axis">
              {[0, 7, 14, 30, 45, 60].map((d) => <span key={d} style={{ '--d': d } as React.CSSProperties}>{d === 60 ? '60+' : d}</span>)}
            </div>
            <span>Why (top drivers)</span>
            <span>Status</span>
          </div>
          {engines.map((e) => <div role="listitem" key={e.engine_id}><RunwayRow e={e} day={day} /></div>)}
        </div>
      )}

      <div className="legend">
        <span><i className="lg lg--band" />Remaining life, 80 % interval (days)</span>
        <span><i className="lg lg--low" />Conservative bound used for decisions</span>
        <span><i className="lg lg--plan" />Planned removal</span>
        <span><i className="lg lg--crit" />0 to 7 days</span>
        <span><i className="lg lg--warn" />7 to 30 days</span>
      </div>
    </section>
  )
}
