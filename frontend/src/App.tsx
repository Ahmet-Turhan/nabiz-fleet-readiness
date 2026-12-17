// Uygulama iskeleti: üst çubuk (7 ekran + salt okunur simülasyon günü + demo rol + dil seçimi) ve yönlendirme.
// Zamanı ilerleten düğmeler yalnızca demo modunda görünür (D-065).
import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { LANGS, useLang } from './i18n/lang'
import { DEMO_STORE, initialDemo } from './demo'
import { HORIZON, useDay } from './lib'
import { HOME, ROLE_STORE, ROLES, RoleContext, initialRole, useRole, type Role } from './role'
import EngineDetail from './pages/EngineDetail'
import ManagerSummary from './pages/ManagerSummary'
import Overview from './pages/Overview'
import Parts from './pages/Parts'
import PlanPage from './pages/Plan'
import ScenarioLab from './pages/ScenarioLab'
import Briefing from './pages/Briefing'
import WorkOrders from './pages/WorkOrders'
import { AssistantPanel } from './components/Assistant'

const NAV = [
  { to: '/', key: 'nav.overview' },
  { to: '/summary', key: 'nav.manager' },
  { to: '/engines', key: 'nav.engines' },
  { to: '/plan', key: 'nav.plan' },
  { to: '/parts', key: 'nav.parts' },
  { to: '/work-orders', key: 'nav.work_orders' },
  { to: '/scenarios', key: 'nav.scenarios' },
] as const

function useDemo(): [boolean, (v: boolean) => void] {
  const [demo, setDemo] = useState(() => {
    let stored: string | null = null
    try { stored = localStorage.getItem(DEMO_STORE) } catch { /* gizli sekme */ }
    return initialDemo(window.location.search, stored)
  })
  useEffect(() => {
    try { localStorage.setItem(DEMO_STORE, demo ? '1' : '0') } catch { /* gizli sekme: hatırlanmaz */ }
  }, [demo])
  return [demo, setDemo]
}

function TimeControl({ demo }: { demo: boolean }) {
  const [day, setDay] = useDay()
  const { t } = useLang()
  return (
    <div className="timectl" role="group" aria-label={t('time.group')}>
      <span className="simday" aria-live="polite"><span>{t('time.simday')}</span> <b>{day}</b></span>
      {demo && <>
      <button className="btn" type="button" onClick={() => setDay(day + 1)} disabled={day >= HORIZON}>{t('time.day')}</button>
      <button className="btn" type="button" onClick={() => setDay(day + 7)} disabled={day >= HORIZON}>{t('time.week')}</button>
      <button className="btn" type="button" onClick={() => setDay(0)} disabled={day === 0}>{t('time.reset')}</button>
      </>}
    </div>
  )
}

/** Demo rol seçimi: gerçek giriş yok; seçenekler "demo" olarak etiketli. */
function RoleSwitch() {
  const { role, setRole } = useRole()
  const { t } = useLang()
  const navigate = useNavigate()
  const { search } = useLocation()
  // rol değişince o rolün açılış ekranına gidilir (simülasyon günü korunur)
  const change = (r: Role) => { setRole(r); navigate({ pathname: HOME[r], search }) }
  return (
    <label className="rolesw" title={t('role.hint')}>
      <span className="visually-hidden">{t('role.label')}</span>
      <select value={role} onChange={(e) => change(e.target.value as Role)}>
        {ROLES.map((r) => <option key={r} value={r}>{t(`role.${r}`)}</option>)}
      </select>
    </label>
  )
}

function useStoredRole(): [Role, (r: Role) => void] {
  const [role, setRole] = useState<Role>(() => {
    try { return initialRole(localStorage.getItem(ROLE_STORE)) } catch { return 'planner' }
  })
  useEffect(() => {
    try { localStorage.setItem(ROLE_STORE, role) } catch { /* gizli sekme: hatırlanmaz */ }
  }, [role])
  return [role, setRole]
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

/** İlk açılışta kök adres, rolün açılış ekranına yönlenir (yalnızca bir kez; sonra kullanıcı serbestçe gezer). */
function useRoleHome(role: Role) {
  const { pathname, search } = useLocation()
  const navigate = useNavigate()
  const done = useRef(false)
  useEffect(() => {
    if (done.current) return
    done.current = true
    if (pathname === '/' && HOME[role] !== '/') navigate({ pathname: HOME[role], search }, { replace: true })
  }, [pathname, search, role, navigate])
}

export default function App() {
  const { search } = useLocation()
  const { t } = useLang()
  const [demo, setDemo] = useDemo()
  const [role, setRole] = useStoredRole()
  const [assist, setAssist] = useState(false)
  const closeAssist = useCallback(() => setAssist(false), [])
  useRoleHome(role)
  return (
    <RoleContext.Provider value={{ role, setRole }}>
      <header className="topbar">
        <div className="wrap">
          <NavLink className="wordmark" to={{ pathname: HOME[role], search }}><img src="/brand/nabiz-mark-dark.svg" alt="" />NABIZ</NavLink>
          <span className="chip chip--sim">{t('app.simulated')}</span>
          <nav className="nav" aria-label={t('app.nav')}>
            {NAV.map((n) => (
              <NavLink key={n.to} to={{ pathname: n.to, search }} end={n.to === '/'}>{t(n.key)}</NavLink>
            ))}
          </nav>
          <TimeControl demo={demo} />
          <button className="btn assist-toggle" type="button" aria-expanded={assist} aria-controls="assistant"
            onClick={() => setAssist((v) => !v)}>{t('as.open')}</button>
          <RoleSwitch />
          <LangSwitch />
        </div>
      </header>
      <main className="wrap page">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/summary" element={<ManagerSummary />} />
          <Route path="/engines" element={<EngineDetail />} />
          <Route path="/engines/:id" element={<EngineDetail />} />
          <Route path="/plan" element={<PlanPage />} />
          <Route path="/parts" element={<Parts />} />
          <Route path="/work-orders" element={<WorkOrders />} />
          <Route path="/scenarios" element={<ScenarioLab />} />
          <Route path="/briefing" element={<Briefing />} />
          <Route path="*" element={<div className="empty"><strong>{t('app.not_found')}</strong>{t('app.not_found_hint')}</div>} />
        </Routes>
      </main>
      <AssistantPanel id="assistant" open={assist} onClose={closeAssist} />
      <footer className="foot">
        <div className="wrap foot-row">
          <span>{t('app.footer')}</span>
          <label className="inline-check demo-toggle" title={t('time.demo_hint')}>
            <input type="checkbox" checked={demo} onChange={(e) => setDemo(e.target.checked)} />
            {t('time.demo')}
          </label>
        </div>
      </footer>
    </RoleContext.Provider>
  )
}
