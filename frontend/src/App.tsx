// Uygulama iskeleti: üst çubuk (5 ekran + simülasyon günü + dil seçimi) ve yönlendirme
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { LANGS, useLang } from './i18n/lang'
import { HORIZON, useDay } from './lib'
import EngineDetail from './pages/EngineDetail'
import Overview from './pages/Overview'
import Parts from './pages/Parts'
import PlanPage from './pages/Plan'
import ScenarioLab from './pages/ScenarioLab'

const NAV = [
  { to: '/', key: 'nav.overview' },
  { to: '/engines', key: 'nav.engines' },
  { to: '/plan', key: 'nav.plan' },
  { to: '/parts', key: 'nav.parts' },
  { to: '/scenarios', key: 'nav.scenarios' },
] as const

function TimeControl() {
  const [day, setDay] = useDay()
  const { t } = useLang()
  return (
    <div className="timectl" role="group" aria-label={t('time.group')}>
      <span className="simday" aria-live="polite"><span>{t('time.simday')}</span> <b>{day}</b></span>
      <button className="btn" type="button" onClick={() => setDay(day + 1)} disabled={day >= HORIZON}>{t('time.day')}</button>
      <button className="btn" type="button" onClick={() => setDay(day + 7)} disabled={day >= HORIZON}>{t('time.week')}</button>
      <button className="btn" type="button" onClick={() => setDay(0)} disabled={day === 0}>{t('time.reset')}</button>
    </div>
  )
}

function LangSwitch() {
  const { lang, setLang, t } = useLang()
  return (
    <div className="langsw" role="group" aria-label={t('app.lang')}>
      {LANGS.map((l) => (
        <button key={l} type="button" lang={l} aria-pressed={lang === l} onClick={() => setLang(l)}>{l.toUpperCase()}</button>
      ))}
    </div>
  )
}

export default function App() {
  const { search } = useLocation()
  const { t } = useLang()
  return (
    <>
      <header className="topbar">
        <div className="wrap">
          <NavLink className="wordmark" to={{ pathname: '/', search }}>NABIZ</NavLink>
          <span className="chip chip--sim">{t('app.simulated')}</span>
          <nav className="nav" aria-label={t('app.nav')}>
            {NAV.map((n) => (
              <NavLink key={n.to} to={{ pathname: n.to, search }} end={n.to === '/'}>{t(n.key)}</NavLink>
            ))}
          </nav>
          <TimeControl />
          <LangSwitch />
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
          <Route path="*" element={<div className="empty"><strong>{t('app.not_found')}</strong>{t('app.not_found_hint')}</div>} />
        </Routes>
      </main>
      <footer className="foot">
        <div className="wrap">{t('app.footer')}</div>
      </footer>
    </>
  )
}
