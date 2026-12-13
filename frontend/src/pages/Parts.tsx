// Ekran 4: merkez depodaki modül kitleri, yoldaki siparişler, overhaul'daki motorlar, parça riski
import { useApi, type Kit, type Parts as PartsData } from '../api'
import { Sparkline } from '../components/XYChart'
import { DayLink, ErrorBox, Skeleton } from '../ui'
import { baseName, num, useDay } from '../lib'

function kitStatus(k: Kit) {
  if (k.on_hand === 0 && k.waiting_overhauls > 0) return <span className="chip chip--parts">Short, {k.waiting_overhauls} waiting</span>
  if (k.on_hand === 0) return <span className="chip chip--crit">Empty</span>
  if (k.on_hand <= Math.ceil(k.base_stock / 4)) return <span className="chip chip--warn">Tight</span>
  return <span className="chip chip--ok">Covered</span>
}

export default function Parts() {
  const [day] = useDay()
  const { data: p, error, loading } = useApi<PartsData>(`/parts?day=${day}`)

  return (
    <section className={`screen${loading && p ? ' is-stale' : ''}`}>
      <div className="screen-head">
        <h1>Parts &amp; inventory</h1>
        <p>Module kits at the central depot. Each used kit is reordered; kits for a predicted fault are ordered before removal.</p>
      </div>
      {error && <ErrorBox error={error} />}
      {!p && !error && <Skeleton rows={6} />}
      {p && (
        <>
          <div className="table-wrap">
            <table className="data">
              <thead><tr>
                <th>Module kit</th><th className="r">On hand</th><th className="r">On order</th><th className="r">Base stock</th>
                <th className="r">Lead time</th><th>Stock, day 0 to {p.day}</th><th>Status</th>
              </tr></thead>
              <tbody>
                {p.kits.map((k) => (
                  <tr key={k.kit_id} className={k.on_hand === 0 ? 'risk' : ''}>
                    <td>{k.kit_id}</td>
                    <td className="measured">{k.on_hand}</td>
                    <td className="measured">{k.in_transit}</td>
                    <td className="measured">{k.base_stock}</td>
                    <td className="measured">{k.lead_time_days} d</td>
                    <td><Sparkline values={k.history} max={k.base_stock + 2} label={`${k.kit_id} stock history`} /></td>
                    <td>{kitStatus(k)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="parts-grid">
            <div>
              <h2 className="sub">Engines with parts risk</h2>
              {p.parts_risk_engines.length === 0 ? (
                <div className="empty"><strong>No parts risk</strong>Every engine near removal has its predicted kits in stock or arriving in time.</div>
              ) : (
                <div className="table-wrap">
                  <table className="data">
                    <thead><tr><th>Engine</th><th>Base</th><th className="r">Days left</th><th>Missing kits</th></tr></thead>
                    <tbody>
                      {p.parts_risk_engines.map((e) => (
                        <tr key={e.engine_id} className="risk">
                          <td><DayLink to={`/engines/${e.engine_id}`}>{e.engine_id}</DayLink></td>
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
              <h2 className="sub">Engines in depot overhaul ({p.in_overhaul.length})</h2>
              {p.in_overhaul.length === 0 ? (
                <div className="empty"><strong>Depot is empty</strong>Removed engines appear here until they return as spares.</div>
              ) : (
                <div className="table-wrap">
                  <table className="data">
                    <thead><tr><th>Engine</th><th>Returns to</th><th className="r">Expected back</th></tr></thead>
                    <tbody>
                      {p.in_overhaul.map((e) => (
                        <tr key={e.engine_id}>
                          <td><DayLink to={`/engines/${e.engine_id}`}>{e.engine_id}</DayLink></td>
                          <td>{baseName(e.base_id)}</td>
                          <td className="measured">{e.expected_return_day != null ? `day ${Math.ceil(e.expected_return_day)}` : 'waiting for kits'}</td>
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
