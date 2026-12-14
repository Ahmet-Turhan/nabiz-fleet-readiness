// Ekran 4: merkez depodaki modül kitleri, yoldaki siparişler, overhaul'daki motorlar, parça riski
import { useApi, type Kit, type Parts as PartsData } from '../api'
import { Sparkline } from '../components/XYChart'
import { DayLink, ErrorBox, InfoTip, Skeleton, Term } from '../ui'
import { translate, useLang } from '../i18n/lang'
import { baseName, num, useDay } from '../lib'
import { partsSummary } from '../summary'

function kitStatus(k: Kit) {
  if (k.on_hand === 0 && k.waiting_overhauls > 0) return <span className="chip chip--parts">{translate('pa.short', { n: k.waiting_overhauls })}</span>
  if (k.on_hand === 0) return <span className="chip chip--crit">{translate('pa.empty')}</span>
  if (k.on_hand <= Math.ceil(k.base_stock / 4)) return <span className="chip chip--warn">{translate('pa.tight')}</span>
  return <span className="chip chip--ok">{translate('pa.covered')}</span>
}

export default function Parts() {
  const [day] = useDay()
  const { t } = useLang()
  const { data: p, error, loading } = useApi<PartsData>(`/parts?day=${day}`)

  return (
    <section className={`screen${loading && p ? ' is-stale' : ''}`}>
      <div className="screen-head">
        <h1>{t('nav.parts')}</h1>
        <p>{t('pa.lead')}</p>
      </div>
      {error && <ErrorBox error={error} />}
      {!p && !error && <Skeleton rows={6} />}
      {p && (
        <>
          <p className="screen-sum">{partsSummary({
            emptyKits: p.kits.filter((k) => k.on_hand === 0).length, kitTypes: p.kits.length,
            partsRisk: p.parts_risk_engines.length, inDepot: p.in_overhaul.length,
          }, t)}</p>
          <div className="table-wrap">
            <table className="data">
              <thead><tr>
                <th>{t('pa.col_kit')}</th><th className="r">{t('pa.col_on_hand')}</th><th className="r">{t('pa.col_on_order')}</th><th className="r"><Term k="gl.base_stock">{t('pa.col_base_stock')}</Term></th>
                <th className="r"><Term k="gl.lead_time">{t('pa.col_lead')}</Term></th><th>{t('pa.col_history', { day: p.day })}<InfoTip k="gl.read_stock" /></th><th>{t('common.status')}</th>
              </tr></thead>
              <tbody>
                {p.kits.map((k) => (
                  <tr key={k.kit_id} className={k.on_hand === 0 ? 'risk' : ''}>
                    <td>{k.kit_id}</td>
                    <td className="measured">{k.on_hand}</td>
                    <td className="measured">{k.in_transit}</td>
                    <td className="measured">{k.base_stock}</td>
                    <td className="measured">{t('unit.d', { n: k.lead_time_days })}</td>
                    <td><Sparkline values={k.history} max={k.base_stock + 2} label={t('pa.history', { kit: k.kit_id })} /></td>
                    <td>{kitStatus(k)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="parts-grid">
            <div>
              <h2 className="sub">{t('pa.risk_title')}</h2>
              {p.parts_risk_engines.length === 0 ? (
                <div className="empty"><strong>{t('pa.risk_none_title')}</strong>{t('pa.risk_none_text')}</div>
              ) : (
                <div className="table-wrap">
                  <table className="data">
                    <thead><tr><th>{t('common.engine')}</th><th>{t('common.base')}</th><th className="r">{t('pa.col_left')}</th><th>{t('pa.col_missing')}</th></tr></thead>
                    <tbody>
                      {p.parts_risk_engines.map((e) => (
                        <tr key={e.serial} className="risk">
                          <td><DayLink to={`/engines/${e.serial}`}>{e.serial}</DayLink></td>
                          <td>{baseName(e.base_id)}</td>
                          <td className="measured">{num(e.days_left)}</td>
                          <td>{e.kits.join(', ')}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
            <div>
              <h2 className="sub">{t('pa.overhaul_title', { n: p.in_overhaul.length })}</h2>
              {p.in_overhaul.length === 0 ? (
                <div className="empty"><strong>{t('pa.depot_empty')}</strong>{t('pa.depot_empty_text')}</div>
              ) : (
                <div className="table-wrap">
                  <table className="data">
                    <thead><tr><th>{t('common.engine')}</th><th>{t('pa.col_returns')}</th><th className="r">{t('pa.col_back')}</th></tr></thead>
                    <tbody>
                      {p.in_overhaul.map((e) => (
                        <tr key={e.serial}>
                          <td><DayLink to={`/engines/${e.serial}`}>{e.serial}</DayLink></td>
                          <td>{baseName(e.base_id)}</td>
                          <td className="measured">{e.expected_return_day != null ? t('unit.day_n', { n: Math.ceil(e.expected_return_day) }) : t('pa.waiting')}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  )
}
