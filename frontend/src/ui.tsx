// Küçük ortak bileşenler
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { ApiError, Risk } from './api'
import { rich, useLang } from './i18n/lang'
import type { Key } from './i18n/messages'
import { errorText, useDay } from './lib'

export function DayLink({ to, children, className }: { to: string; children: React.ReactNode; className?: string }) {
  const [day] = useDay()
  return <Link className={className} to={day ? `${to}${to.includes('?') ? '&' : '?'}day=${day}` : to}>{children}</Link>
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

export type GlossKey = Extract<Key, `gl.${string}`>

/** Sözlük açıklaması: fareyle üzerine gelince veya klavye odağında görünür, dokunma/tıklama sabitler; Esc, dışarı
 *  tıklama ve kaydırma kapatır. Kutu "fixed" konumlanır, böylece kaydırılabilir tablolar onu kesmez. */
function Hint({ k, trigger, className }: { k: GlossKey; trigger: ReactNode; className: string }) {
  const { t } = useLang()
  const id = useId()
  const [pinned, setPinned] = useState(false)
  const [hover, setHover] = useState(false)
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null)
  const root = useRef<HTMLSpanElement>(null)
  const shown = (pinned || hover) && pos != null

  // konumu tetikleyiciye göre hesapla; sağ kenardan taşacaksa sola kaydır
  const measure = () => {
    const r = root.current?.getBoundingClientRect()
    if (!r) return
    const vw = document.documentElement.clientWidth
    const w = Math.min(320, vw - 16)
    setPos({ top: r.bottom + 6, left: Math.max(8, Math.min(r.left, vw - w - 8)) })
  }

  useEffect(() => {
    if (!pinned && !hover) return
    const out = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) { setPinned(false); setHover(false) } }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { setPinned(false); setHover(false) } }
    const scroll = () => { setPinned(false); setHover(false) }
    document.addEventListener('pointerdown', out)
    document.addEventListener('keydown', esc)
    window.addEventListener('scroll', scroll, { capture: true, passive: true })
    return () => {
      document.removeEventListener('pointerdown', out)
      document.removeEventListener('keydown', esc)
      window.removeEventListener('scroll', scroll, { capture: true })
    }
  }, [pinned, hover])

  return (
    <span ref={root} className={`gloss ${className}`}
      onPointerEnter={(e) => { if (e.pointerType === 'mouse') { measure(); setHover(true) } }}
      onPointerLeave={(e) => { if (e.pointerType === 'mouse') setHover(false) }}>
      <button type="button" className="gloss-trigger" aria-expanded={shown} aria-describedby={shown ? id : undefined}
        onFocus={() => { measure(); setHover(true) }} onBlur={() => setHover(false)}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); measure(); setPinned((o) => !o) }}>
        {trigger}
      </button>
      {shown && <span id={id} role="tooltip" className="gloss-box" style={{ top: pos.top, left: pos.left }}>{t(k)}</span>}
    </span>
  )
}

/** Metin içindeki terim: noktalı alt çizgiyle işaretlenir, açıklaması sözlükten gelir. */
export function Term({ k, children }: { k: GlossKey; children: ReactNode }) {
  return <Hint k={k} className="gloss--term" trigger={children} />
}

/** Başlık yanındaki "?" düğmesi: grafiğin veya göstergenin nasıl okunacağı. */
export function InfoTip({ k }: { k: GlossKey }) {
  const { t } = useLang()
  return <Hint k={k} className="gloss--icon" trigger={<><span aria-hidden="true">?</span><span className="visually-hidden">{t('gl.more')}</span></>} />
}
