// Ekran: yönetici özeti (Faz 7, C2). Tek istekte bugün, son N gün, risk/aksiyon ve yıllık görünüm; ayrıntı için ilgili ekrana gider.
import { useApi, type ManagerSummary as Summary } from '../api'
import { useLang } from '../i18n/lang'
import { baseName, num, pct, useDay } from '../lib'
import { DayLink, ErrorBox, Skeleton, Term } from '../ui'

export default function ManagerSummary() {
  const [day] = useDay()
  const { t } = useLang()
  const { data: m, error, loading } = useApi<Summary>(`/fleet/manager-summary?day=${day}`)
  if (error) return <section className="screen"><ErrorBox error={error} /></section>

  const below = m?.today.bases.filter((b) => b.below_demand) ?? []
  const lost = m ? m.window.nmcm_days + m.window.nmcs_days : 0
  return (
    <section className={`screen${loading ? ' is-stale' : ''}`}>
      <div className="screen-head">
        <h1>{t('nav.manager')}</h1>
        <p>{t('mg.lead')}</p>
      </div>
      {!m ? <Skeleton rows={6} /> : (
        <>
          <p className="screen-sum">
            {t(below.length ? 'mg.sum_below' : 'mg.sum_ok', { mc: pct(m.today.readiness), n: below.length, list: below.map((b) => baseName(b.base_id)).join(', ') })}{' '}
            {t('mg.sum_window', { days: m.window.days, mc: pct(m.window.mc_mean, 1) })}{' '}
            {m.outlook && t('sc.p10', { pct: pct(m.outlook.mc_p10, 1) })}
          </p>

          <div className="panels mg-grid">
            <div>
              <p className="panel-title"><Term k="gl.mc">{t('mg.today')}</Term></p>
              <p className="big-reading">{pct(m.today.readiness)}</p>
              <p className="muted">{t('mg.ready_of', { ready: m.today.ready, assigned: m.today.assigned })}</p>
              <dl className="kv">
                {m.today.bases.map((b) => (
                  <div key={b.base_id} className="kv-row">
                    <dt>{baseName(b.base_id)}</dt>
                    <dd><span className="measured">{pct(b.readiness)}</span> <span className="muted">{t('mg.required', { pct: pct(b.required) })}</span>
                      {b.below_demand && <> <span className="chip chip--crit">{t('mg.below')}</span></>}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div>
              <p className="panel-title">{t('mg.window', { days: m.window.days })}</p>
              <p className="big-reading">{pct(m.window.mc_mean, 1)}</p>
              <p className="muted">{t('mg.window_days', { from: m.window.from_day, to: m.window.to_day })}</p>
              <dl className="kv">
                <div className="kv-row"><dt>{t('mg.base_days_below')}</dt><dd className="measured">{m.window.base_days_below}</dd></div>
                <div className="kv-row"><dt><Term k="gl.nmcm">NMCM</Term></dt><dd>{t('mg.ac_days', { n: m.window.nmcm_days })}</dd></div>
                <div className="kv-row"><dt><Term k="gl.nmcs">NMCS</Term></dt><dd>{t('mg.ac_days', { n: m.window.nmcs_days })}</dd></div>
              </dl>
              {lost > 0 && <p className="note-text">{t(m.window.nmcs_days > m.window.nmcm_days ? 'mg.lost_supply' : 'mg.lost_maint')}</p>}
            </div>
            <div>
              <p className="panel-title">{t('mg.risk_actions')}</p>
              <dl className="kv">
                <div className="kv-row"><dt><Term k="gl.risk">{t('mg.crit_engines')}</Term></dt><dd><span className="measured">{m.risk.critical}</span>
                  {m.risk.critical_unplanned > 0 && <> <span className="chip chip--crit">{t('mg.unplanned', { n: m.risk.critical_unplanned })}</span></>}</dd></div>
                <div className="kv-row"><dt>{t('mg.warn_engines')}</dt><dd className="measured">{m.risk.warning}</dd></div>
                <div className="kv-row"><dt>{t('mg.parts_risk')}</dt><dd className="measured">{m.risk.parts_risk}</dd></div>
                <div className="kv-row"><dt>{t('mg.alerts')}</dt><dd className="measured">{m.alerts.total}</dd></div>
                <div className="kv-row"><dt>{t('mg.wo_active')}</dt><dd>{t('mg.wo_counts', { open: m.actions.open, assigned: m.actions.assigned })}</dd></div>
                <div className="kv-row"><dt>{t('mg.wo_done')}</dt><dd className="measured">{m.actions.completed}</dd></div>
              </dl>
              {m.actions.overtaken > 0 && <p className="note-text">{t('wo.sum_overtaken', { n: m.actions.overtaken })}</p>}
              <p className="mg-links"><DayLink to="/">{t('mg.go_overview')}</DayLink> <DayLink to="/work-orders">{t('mg.go_wo')}</DayLink></p>
            </div>
            <div>
              <p className="panel-title">{t('mg.outlook')}</p>
              {!m.outlook ? <p className="note-text">{t('mg.no_outlook')}</p> : (
                <>
                  <p className="big-reading">{pct(m.outlook.mc_mean, 1)}</p>
                  <p className="muted">{t('mg.outlook_years', { n: m.outlook.replications })}</p>
                  <dl className="kv">
                    <div className="kv-row"><dt>{t('mg.p10')}</dt><dd className="measured">{pct(m.outlook.mc_p10, 1)}</dd></div>
                    <div className="kv-row"><dt><Term k="gl.unscheduled">{t('mg.unscheduled')}</Term></dt>
                      <dd><span className="measured">{pct(m.outlook.unscheduled_rate, 1)}</span> <span className="muted">{t('mg.vs_rule', { v: pct(m.outlook.rule_unscheduled_rate, 1) })}</span></dd></div>
                    {m.outlook.cost_change != null && <div className="kv-row"><dt>{t('mg.cost')}</dt><dd><span className="measured">{m.outlook.cost_change > 0 ? '+' : ''}{pct(m.outlook.cost_change, 1)}</span> <span className="muted">{t('mg.cost_vs_rule')}</span></dd></div>}
                  </dl>
                  <p className="mg-links"><DayLink to="/scenarios">{t('mg.go_scenarios')}</DayLink></p>
                </>
              )}
            </div>
          </div>
          <p className="footnote">{t('mg.footnote', { n: num(m.window.days, 0) })}</p>
        </>
      )}
    </section>
  )
}
