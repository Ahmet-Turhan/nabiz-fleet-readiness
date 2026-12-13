// Küçük ortak bileşenler
import { Link } from 'react-router-dom'
import type { Risk } from './api'
import { useDay } from './lib'

export function DayLink({ to, children, className }: { to: string; children: React.ReactNode; className?: string }) {
  const [day] = useDay()
  return <Link className={className} to={day ? `${to}?day=${day}` : to}>{children}</Link>
}

export function RiskChip({ risk }: { risk: Risk }) {
  if (!risk) return null
  const cls = risk === 'Critical' ? 'chip--crit' : risk === 'Warning' ? 'chip--warn' : 'chip--ok'
  return <span className={`chip ${cls}`}>{risk}</span>
}

export function ErrorBox({ error }: { error: string }) {
  return (
    <div className="empty" role="alert">
      <strong>Could not load data</strong>
      {error}. Is the API running? Start it with <code>uvicorn nabiz.api.main:app --app-dir src</code>.
    </div>
  )
}

export function Skeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="skeleton-stack" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton" />)}
    </div>
  )
}
