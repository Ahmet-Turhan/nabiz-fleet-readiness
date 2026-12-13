// Uygulama iskeleti: üst çubuk (5 ekran + simülasyon günü kontrolü) ve yönlendirme
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { HORIZON, useDay } from './lib'
import EngineDetail from './pages/EngineDetail'
import Overview from './pages/Overview'
import Parts from './pages/Parts'
import PlanPage from './pages/Plan'
import ScenarioLab from './pages/ScenarioLab'

const NAV = [
  { to: '/', label: 'Fleet overview' },
  { to: '/engines', label: 'Engine detail' },
  { to: '/plan', label: 'Maintenance plan' },
  { to: '/parts', label: 'Parts & inventory' },
  { to: '/scenarios', label: 'Scenario lab' },
]

function TimeControl() {
  const [day, setDay] = useDay()
  return (
    <div className="timectl" role="group" aria-label="Simulation time">
      <span className="simday" aria-live="polite"><span>Sim day</span> <b>{day}</b></span>
      <button className="btn" type="button" onClick={() => setDay(day + 1)} disabled={day >= HORIZON}>+1 day</button>
      <button className="btn" type="button" onClick={() => setDay(day + 7)} disabled={day >= HORIZON}>+1 week</button>
      <button className="btn" type="button" onClick={() => setDay(0)} disabled={day === 0}>Reset</button>
    </div>
  )
}

export default function App() {
  const { search } = useLocation()
  return (
    <>
      <header className="topbar">
        <div className="wrap">
          <NavLink className="wordmark" to={{ pathname: '/', search }}>NABIZ</NavLink>
          <span className="chip chip--sim">Simulated data</span>
          <nav className="nav" aria-label="Main">
            {NAV.map((n) => (
              <NavLink key={n.to} to={{ pathname: n.to, search }} end={n.to === '/'}>{n.label}</NavLink>
            ))}
          </nav>
          <TimeControl />
        </div>
      </header>
      <main className="wrap page">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/engines" element={<EngineDetail />} />
          <Route path="/engines/:id" element={<EngineDetail />} />
          <Route path="/plan" element={<PlanPage />} />
          <Route path="/parts" element={<Parts />} />
          <Route path="/scenarios" element={<ScenarioLab />} />
          <Route path="*" element={<div className="empty"><strong>Page not found</strong>Use the menu above.</div>} />
        </Routes>
      </main>
      <footer className="foot">
        <div className="wrap">
          Simulated fleet for decision-support research. Engine data: NASA N-CMAPSS (simulated commercial turbofan, CC0 1.0).
          Readiness counts engine-related causes only. Costs are relative units.
        </div>
      </footer>
    </>
  )
}
