// Küçük ortak bileşenler
import { Link } from 'react-router-dom'
import type { ApiError, Risk } from './api'
import { rich, useLang } from './i18n/lang'
import { errorText, useDay } from './lib'

export function DayLink({ to, children, className }: { to: string; children: React.ReactNode; className?: string }) {
  const [day] = useDay()
  return <Link className={className} to={day ? `${to}?day=${day}` : to}>{children}</Link>
}

export function RiskChip({ risk }: { risk: Risk }) {
  const { t } = useLang()
  if (!risk) return null
  const cls = risk === 'Critical' ? 'chip--crit' : risk === 'Warning' ? 'chip--warn' : 'chip--ok'
  return <span className={`chip ${cls}`}>{t(`risk.${risk}`)}</span>
}

export function ErrorBox({ error }: { error: ApiError }) {
  const { t } = useLang()
  // API'ye ulaşılamıyorsa veya sunucu hatasıysa başlatma ipucu; diğer hatalarda sadece metin
  const down = error.code === 'network' || error.code === 'server.error' || (error.code === 'http' && Number(error.params.status) >= 500)
  return (
    <div className="empty" role="alert">
      <strong>{t('ui.error_title')}</strong>
      {down ? rich('ui.error_text', { error: errorText(error), cmd: <code>uvicorn nabiz.api.main:app --app-dir src</code> }) : errorText(error)}
    </div>
  )
}

export function Skeleton({ rows = 3 }: { rows?: number }) {
  const { t } = useLang()
  return (
    <div className="skeleton-stack" aria-busy="true" aria-label={t('ui.loading')}>
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton" />)}
    </div>
  )
}
