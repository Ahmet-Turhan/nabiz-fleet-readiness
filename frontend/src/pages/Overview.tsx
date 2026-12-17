// Ekran 1: filo özeti + hazırlık pisti (her motorun temkinli kalan ömür aralığı tek gün ekseninde)
import { useState } from 'react'
import { useApi, type Alert, type AlertAccuracy, type Alerts, type EngineList, type EngineRow, type FleetSummary } from '../api'
import XYChart from '../components/XYChart'
import { DayLink, ErrorBox, InfoTip, RiskChip, Skeleton, Term } from '../ui'
import { maybe, rich, useLang } from '../i18n/lang'
import { baseName, diagnosisText, featureLabel, featureName, num, pct, positionName, statusLabel, useDay } from '../lib'
import { WorkOrderButton } from '../components/WorkOrderButton'
import { useActiveWorkOrders } from '../workorders'

const AXIS = 60
const clamp = (v: number) => Math.max(0, Math.min(AXIS, v))

function BaseReading({ title, ready, assigned, readiness, required, below, nmcm, nmcs }: {
  title: string; ready: number; assigned: number; readiness: number; required: number; below?: boolean; nmcm: number; nmcs: number
}) {
  const { t, lang } = useLang()
  // büyük okuma: sayı ve % işareti ayrı çizilir; TR'de % önde
  const v = Math.round(readiness * 100)
  return (
    <div>
      <p className="panel-title">{title}</p>
      <p className={`reading${below ? ' reading--below' : ''}`}>{lang === 'tr' ? <><small>%</small>{v}</> : <>{v}<small> %</small></>}</p>
      <div className="base-meta"><span>{below ? <Term k="gl.demand">{t('ov.below')}</Term> : <Term k="gl.mc">{t('ov.ready')}</Term>}</span><span className="measured">{ready} / {assigned}</span></div>
      <div className={`target${below ? ' target--below' : ''}`} style={{ '--v': readiness * 100, '--t': required * 100 } as React.CSSProperties}>
        <i /><b />
      </div>
      {/* hazır olmayan uçakların nedeni: bakım (NMCM) ve tedarik (NMCS) */}
      <div className="base-meta nmc">
        <span><Term k="gl.nmcm">NMCM</Term> <span className="measured">{nmcm}</span></span>
        <span><Term k="gl.nmcs">NMCS</Term> <span className="measured">{nmcs}</span></span>
      </div>
    </div>
  )
}

function RunwayRow({ e, day }: { e: EngineRow; day: number }) {
  const { t } = useLang()
  const plan = e.planned_removal_day != null ? e.planned_removal_day - day : null
  const lo = clamp(e.days_left), mid = clamp(e.days_mid), hi = clamp(e.days_high)
  const why = e.top_reasons ?? []
  // ikincil nedenler: sensör adı bazında tekrarsız, ilk nedenin sensörü hariç
  const others = [...new Set(why.slice(1).map(featureName))].filter((n) => !why[0] || n !== featureName(why[0])).slice(0, 2)
  const desc = t('ov.range', { lo: e.days_left, hi: e.days_high }) + (plan != null ? t('ov.planned', { n: plan }) : t('ov.not_planned'))
  return (
    <DayLink className="rw-row" to={`/engines/${e.serial}`}>
      <span className="rw-id"><strong>{e.serial}</strong><span>{diagnosisText(e.diagnosis.status, e.diagnosis.predicted_mode)}</span></span>
      <span className="rw-base">{baseName(e.base_id)}, {e.aircraft_id} {positionName(e.position)}</span>
      <div className="track" aria-label={desc}>
        <div className="band" style={{ '--lo': lo, '--mid': Math.max(lo, mid), '--hi': Math.max(hi, lo + 0.6) } as React.CSSProperties}><i /></div>
        {plan != null && plan >= 0 && plan <= AXIS && <span className="plan-mark" style={{ '--p': plan } as React.CSSProperties} />}
      </div>
      <span className="rw-why">
        {why[0] ? featureLabel(why[0], false) : t('ov.healthy')}
        <span>{others.length ? t('ov.also', { list: others.join(', ') }) : ' '}</span>
      </span>
      <span className="rw-flags">
        <RiskChip risk={e.risk} />
        {e.status === 'in_maintenance' && <span className="chip">{statusLabel(e.status)}</span>}
        {e.status === 'failed' && <span className="chip chip--crit">{t('chip.failed')}</span>}
        {e.parts_risk_kits.length > 0 && <span className="chip chip--parts">{t('chip.parts')}</span>}
      </span>
    </DayLink>
  )
}

// Uyarı metnindeki liste: en fazla 3 özne, fazlası "ve N tane daha"; üs kodları ada çevrilir
function subjectList(a: Alert, t: ReturnType<typeof useLang>['t']) {
  const names = a.subjects.map((x) => (x.startsWith('ESN-') ? x : baseName(x)))
  const head = names.slice(0, 3).join(', ')
  return names.length > 3 ? t('alert.more', { list: head, n: names.length - 3 }) : head
}

/** Öncelikli uyarılar: önem sırasıyla, her biri bir ekrana bağlı. Ana ekranın kendisine giden bağlantı gösterilmez. */
// Tek motoru gösteren uyarılardan doğrudan iş emri açılabilir (C1)
const ENGINE_ALERTS = new Set(['engine.failed', 'engine.critical_unplanned', 'parts.risk', 'engine.risk_up'])

function AlertBox({ day }: { day: number }) {
  const { t } = useLang()
  const { data } = useApi<Alerts>(`/alerts?day=${day}`)
  const active = useActiveWorkOrders(day)
  if (!data) return null
  const go = (link: string) => link.startsWith('/engines/') ? 'alert.go.engine' : link === '/plan' ? 'alert.go.plan' : link === '/parts' ? 'alert.go.parts' : null
  return (
    <section className="alerts" aria-label={t('alert.title')}>
      <h2 className="panel-title">{t('alert.title')}</h2>
      {data.alerts.length === 0 ? <p className="alerts-none">{t('alert.none')}</p> : (
        <ul>
          {data.alerts.map((a) => {
            const action = go(a.link)
            return (
              <li key={a.code} className={`alert alert--s${a.severity}`}>
                <span>{maybe(`alert.${a.code}`, a.code, { n: a.count, list: subjectList(a, t) })}</span>
                <span className="alert-actions">
                  {action && <DayLink className="alert-go" to={a.link}>{t(action)}</DayLink>}
                  {a.count === 1 && ENGINE_ALERTS.has(a.code) &&
                    <WorkOrderButton serial={a.subjects[0]} existing={active[a.subjects[0]]} source="manual" alert={a.code} />}
                </span>
              </li>
            )
          })}
        </ul>
      )}
      {data.total > data.alerts.length && <p className="footnote">{t('alert.hidden', { n: data.total - data.alerts.length })}</p>}
    </section>
  )
}

/** Risk sınıflarının isabeti (fold dışı tahminler): yakalama, kaçırma, gerçek çıkan Kritik işaretler,
 *  uyarı öncesi süre ve erken alarm oranı (D-082). */
function Accuracy() {
  const { t } = useLang()
  const { data: a } = useApi<AlertAccuracy>('/model/alert-accuracy')
  if (!a) return null
  const share = (v: number) => pct(v, v < 0.1 ? 1 : 0)
  const cells: [string, string, string][] = [
    [t('acc.caught'), share(a.levels.critical.recall), t('acc.caught_text')],
    [t('acc.missed'), share(a.late_miss_rate), t('acc.missed_text')],
    [t('acc.close'), share(a.critical_flags_within_warning), t('acc.close_text')],
    [t('acc.lead'), t('acc.lead_value', { fc: num(a.lead_time.mean_flights, 1) }),
      t('acc.lead_text', { days: num(a.lead_time.mean_days, 0) })],
    [t('acc.early'), num(a.early_alarms.per_1000_flights, 0), t('acc.early_text', { days: num(a.early_alarms.limit_days, 0) })],
  ]
  return (
    <section className="accuracy" aria-label={t('acc.title')}>
      <h2 className="panel-title">{t('acc.title')}<InfoTip k="gl.read_acc" /></h2>
      <div className="panels acc-cells">
        {cells.map(([label, v, text]) => (
          <div key={label}>
            <p className="acc-value measured">{v}</p>
            <p className="acc-label">{label}</p>
            <p className="footnote">{text}</p>
          </div>
        ))}
      </div>
      <p className="footnote">{t('acc.note')}</p>
    </section>
  )
}

export default function Overview() {
  const [day] = useDay()
  const { t } = useLang()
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
        <h1>{t('nav.overview')}</h1>
        <p>{t('ov.lead')}</p>
      </div>

      <AlertBox day={day} />

      {summary.error && <ErrorBox error={summary.error} />}
      {!s && !summary.error && <Skeleton rows={2} />}
      {s && (
        <div className={`panels bases${summary.loading ? ' is-stale' : ''}`}>
          <BaseReading title={t('ov.fleet')} ready={s.fleet.ready} assigned={s.fleet.assigned} readiness={s.fleet.readiness}
            required={Math.max(...s.bases.map((b) => b.required))} nmcm={s.fleet.nmcm} nmcs={s.fleet.nmcs} />
          {s.bases.map((b) => (
            <BaseReading key={b.base_id} title={baseName(b.base_id)} ready={b.ready} assigned={b.assigned} readiness={b.readiness}
              required={b.required} below={b.below_demand} nmcm={b.nmcm} nmcs={b.nmcs} />
          ))}
        </div>
      )}

      {s && s.readiness_trend.length > 1 && (
        <div className="trend-strip">
          <p className="panel-title">{t('ov.trend', { day: s.day })}<InfoTip k="gl.read_trend" /></p>
          <XYChart height={140} label={t('ov.trend', { day: s.day })}
            lines={[{ data: s.readiness_trend.map((t) => ({ x: t.day, y: t.readiness })), name: t('ax.fleet_mc') }]}
            xLabel={t('ax.day')} tipX={(v) => t('unit.day_n', { n: v })}
            hRules={[{ y: 0.8, label: t('common.demand', { pct: pct(0.8) }), className: 'rule rule--goal' }]}
            yDomain={[Math.min(0.6, ...s.readiness_trend.map((t) => t.readiness)), 1]}
            yFormat={(v) => pct(v)} xFormat={(v) => t('ov.tick', { n: v })} />
        </div>
      )}

      <div className="runway-bar">
        <h2>
          {list.data
            ? rich('ov.need', { critical: <span className="measured">{critical}</span>, warning: <span className="measured">{warning}</span> }, critical)
            : t('ov.at_risk')}
          <InfoTip k="gl.read_runway" />
        </h2>
        <div className="filters">
          <label className="inline-field">
            <span>{t('common.base')}</span>
            <select value={base} onChange={(ev) => setBase(ev.target.value)}>
              <option value="">{t('ov.all_bases')}</option>
              {['TRN', 'AIR', 'PAT'].map((b) => <option key={b} value={b}>{baseName(b)}</option>)}
            </select>
          </label>
          <label className="inline-check">
            <input type="checkbox" checked={showNormal} onChange={(ev) => setShowNormal(ev.target.checked)} />
            {t('ov.show_normal')}
          </label>
        </div>
      </div>

      {list.error && <ErrorBox error={list.error} />}
      {!list.data && !list.error && <Skeleton rows={5} />}
      {list.data && engines.length === 0 && (
        <div className="empty"><strong>{t('ov.none_title')}</strong>{t('ov.none_text')}</div>
      )}
      {list.data && engines.length > 0 && (
        <div className={`runway${list.loading ? ' is-stale' : ''}`} role="list" aria-label={t('ov.runway')}>
          <div className="runway-head" aria-hidden="true">
            <span>{t('common.engine')}</span>
            <span>{t('ov.col_base')}</span>
            <div className="axis">
              {[0, 7, 14, 30, 45, 60].map((d) => <span key={d} style={{ '--d': d } as React.CSSProperties}>{d === 60 ? '60+' : d}</span>)}
            </div>
            <span>{t('ov.col_why')}</span>
            <span>{t('common.status')}</span>
          </div>
          {engines.map((e) => <div role="listitem" key={e.serial}><RunwayRow e={e} day={day} /></div>)}
        </div>
      )}

      <div className="legend">
        <span><i className="lg lg--band" /><Term k="gl.interval">{t('ov.lg_band')}</Term></span>
        <span><i className="lg lg--low" /><Term k="gl.bound">{t('ov.lg_low')}</Term></span>
        <span><i className="lg lg--plan" />{t('ov.lg_plan')}</span>
        <span><i className="lg lg--crit" /><Term k="gl.risk">{t('ov.lg_crit')}</Term></span>
        <span><i className="lg lg--warn" />{t('ov.lg_warn')}</span>
      </div>

      <Accuracy />
    </section>
  )
}
