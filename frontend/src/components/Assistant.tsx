// NABIZ Asistan paneli (Faz 8, D3): sağda açılan kurumsal panel. Sohbet balonu yok; her soru bir kayıt satırıdır:
// soru, cevap, sayı kontrolünün sonucu ve dayanılan araçlar. Geçmiş sadece bu sekmede tutulur, sunucuya kaydedilmez.
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ApiError, postAsk, useApi, type AssistantAnswer, type AssistantStatus } from '../api'
import { maybe, num, useLang } from '../i18n/lang'
import { errorText, useDay } from '../lib'

const MAX_CHARS = 500
const HISTORY = 3          // sunucu da en fazla son 3 soru-cevabı kullanır (config/api.toml)
const SUGGESTIONS = ['as.sug_risky', 'as.sug_mc', 'as.sug_lead', 'as.sug_why'] as const

interface Entry { id: number; question: string; day: number; result?: AssistantAnswer; error?: ApiError }

/** Modelin düz metnini paragraf ve madde listesine çevirir (markdown kütüphanesi yok; ** işaretleri atılır). */
function AnswerText({ text }: { text: string }) {
  const blocks: ReactNode[] = []
  let items: string[] = []
  const flush = () => {
    if (items.length) blocks.push(<ul key={blocks.length}>{items.map((x, i) => <li key={i}>{x}</li>)}</ul>)
    items = []
  }
  for (const raw of text.replace(/\*\*/g, '').split('\n')) {
    const line = raw.trim()
    const m = /^[-•*]\s+(.*)$/.exec(line)
    if (m) items.push(m[1])
    else { flush(); if (line) blocks.push(<p key={blocks.length}>{line}</p>) }
  }
  flush()
  return <div className="assist-answer">{blocks}</div>
}

function argText(args: Record<string, unknown>) {
  return Object.entries(args).map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`).join(', ')
}

function Result({ r }: { r: AssistantAnswer }) {
  const { t } = useLang()
  const bad = r.numbers.unverified.length
  return (
    <>
      {r.refused && <p className="chip chip--warn">{t('as.refused')}</p>}
      <AnswerText text={r.answer} />
      {!r.refused && (
        <p className={`assist-check ${bad ? 'assist-check--bad' : r.numbers.checked ? 'assist-check--ok' : ''}`}>
          {bad ? t('as.check_bad', { n: bad, list: r.numbers.unverified.join(', ') })
            : r.numbers.checked ? t('as.check_ok', { n: r.numbers.checked }) : t('as.check_none')}
        </p>
      )}
      {r.sources.length > 0 && (
        <details className="assist-src">
          <summary>{t('as.sources', { n: r.sources.length })}</summary>
          <ul>
            {r.sources.map((s, i) => (
              <li key={i}>
                <span>{maybe(`as.tool.${s.tool}`, s.tool)}</span> <code>{s.api ?? s.tool}</code>
                {Object.keys(s.args).length > 0 && <span className="measured"> {argText(s.args)}</span>}
                {!s.ok && <span className="assist-check--bad"> {t('as.source_failed')}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="assist-meta">
        <span>{r.model}</span>
        <span>{t('as.seconds', { s: num(r.latency_ms / 1000, 1) })}</span>
      </p>
    </>
  )
}

function Notice({ status }: { status?: AssistantStatus }) {
  const { t } = useLang()
  if (!status) return null
  if (!status.configured) return <div className="empty" role="status"><strong>{t('as.off_title')}</strong>{t('as.off_text')}</div>
  return <p className="assist-note">{status.data_leaves_computer ? t('as.note_remote', { provider: status.provider === 'groq' ? 'Groq' : status.provider }) : t('as.note_local')}</p>
}

export function AssistantPanel({ open, onClose, id }: { open: boolean; onClose: () => void; id: string }) {
  const { t, lang } = useLang()
  const [day] = useDay()
  const status = useApi<AssistantStatus>(open ? '/assistant/status' : '')
  const [entries, setEntries] = useState<Entry[]>([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLTextAreaElement>(null)
  const log = useRef<HTMLOListElement>(null)
  const titleId = useId()
  const nextId = useRef(0)
  const configured = status.data?.configured ?? true

  useEffect(() => {
    if (!open) return
    input.current?.focus()
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [open, onClose])

  useEffect(() => { log.current?.lastElementChild?.scrollIntoView({ block: 'nearest' }) }, [entries])

  async function ask(q: string) {
    const text = q.trim()
    if (!text || busy) return
    const history = entries.filter((e) => e.result && !e.result.refused).slice(-HISTORY)
      .map((e) => ({ question: e.question, answer: e.result!.answer }))
    const entry: Entry = { id: ++nextId.current, question: text, day }
    setEntries((xs) => [...xs, entry])
    setQuestion('')
    setBusy(true)
    try {
      const result = await postAsk({ question: text, lang, day, history })
      setEntries((xs) => xs.map((x) => (x.id === entry.id ? { ...x, result } : x)))
    } catch (e) {
      const error = e instanceof ApiError ? e : new ApiError('http', String(e))
      setEntries((xs) => xs.map((x) => (x.id === entry.id ? { ...x, error } : x)))
    } finally {
      setBusy(false)
    }
  }

  const submit = (e: FormEvent) => { e.preventDefault(); void ask(question) }

  return (
    <aside className="assist" id={id} hidden={!open} aria-labelledby={titleId}>
      <header className="assist-head">
        <h2 id={titleId}>{t('as.title')}</h2>
        <button className="btn" type="button" onClick={onClose}>{t('as.close')}</button>
      </header>
      <p className="assist-scope">{t('as.scope')}</p>
      <Notice status={status.data} />
      {status.error && <p className="assist-check assist-check--bad">{errorText(status.error)}</p>}

      <ol className="assist-log" ref={log} aria-live="polite">
        {entries.map((e) => (
          <li key={e.id} className="assist-entry">
            <p className="assist-q"><span>{e.question}</span><span className="measured">{t('as.day', { day: e.day })}</span></p>
            {e.result ? <Result r={e.result} />
              : e.error ? <p className="assist-check assist-check--bad" role="alert">{errorText(e.error)}</p>
                : <p className="assist-working">{t('as.working')}</p>}
          </li>
        ))}
      </ol>

      {entries.length === 0 && configured && (
        <div className="assist-sugg">
          <p className="assist-scope">{t('as.try')}</p>
          {SUGGESTIONS.map((k) => (
            <button key={k} className="btn" type="button" disabled={busy} onClick={() => void ask(t(k))}>{t(k)}</button>
          ))}
        </div>
      )}

      <form className="assist-form" onSubmit={submit}>
        <label className="visually-hidden" htmlFor={`${id}-q`}>{t('as.label')}</label>
        <textarea id={`${id}-q`} ref={input} rows={3} maxLength={MAX_CHARS} value={question} disabled={!configured}
          placeholder={t('as.placeholder')} onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void ask(question) } }} />
        <div className="assist-form-row">
          <span className="measured">{t('as.chars', { n: question.length, max: MAX_CHARS })}</span>
          {entries.length > 0 && <button className="btn" type="button" disabled={busy} onClick={() => setEntries([])}>{t('as.clear')}</button>}
          <button className="btn btn--primary" type="submit" disabled={busy || !configured || !question.trim()}>{t('as.ask')}</button>
        </div>
      </form>
    </aside>
  )
}
