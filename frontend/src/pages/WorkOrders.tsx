// Ekran: iş emirleri ve karar kaydı (Faz 7, C1, D-071). Kayıt tutar; simülasyonu değiştirmez.
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError, postWorkOrderAction, useApi, type WoStatus, type WorkOrderDetail, type WorkOrderList } from '../api'
import { useLang } from '../i18n/lang'
import { alertName } from '../workorders'
import type { Key } from '../i18n/messages'
import { baseName, errorText, statusLabel, useDay } from '../lib'
import { useRole } from '../role'
import { csvSeparator, downloadCsv, logDetail, toCsv, workOrderCsvRows } from '../export'
import { DayLink, ErrorBox, Skeleton } from '../ui'

const STATUSES: WoStatus[] = ['open', 'assigned', 'completed', 'cancelled']
const CHIP: Record<WoStatus, string> = { open: 'chip chip--warn', assigned: 'chip chip--sim', completed: 'chip chip--ok', cancelled: 'chip' }

function StatusChip({ s }: { s: WoStatus }) {
  const { t } = useLang()
  return <span className={CHIP[s]}>{t(`wo.st.${s}`)}</span>
}

function Detail({ id, day, onChange }: { id: number; day: number; onChange: () => void }) {
  const { t, lang } = useLang()
  const { role } = useRole()
  const [v, setV] = useState(0)
  const { data: w, error } = useApi<WorkOrderDetail>(`/work-orders/${id}?day=${day}&v=${v}`)
  const [bay, setBay] = useState<number>()
  const [aday, setAday] = useState<number>()
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<ApiError>()
  if (error) return <ErrorBox error={error} />
  if (!w) return <Skeleton rows={5} />

  async function act(action: string, extra: Record<string, unknown> = {}) {
    setBusy(true)
    setErr(undefined)
    try {
      await postWorkOrderAction(id, { action, sim_day: day, role, ...extra })
      setText('')
      setV((x) => x + 1)
      onChange()
    } catch (e) {
      setErr(e instanceof ApiError ? e : new ApiError('http', String(e)))
    }
    setBusy(false)
  }
  const active = w.status === 'open' || w.status === 'assigned'
  const bayV = bay ?? w.assigned_bay ?? 1
  const dayV = aday ?? w.assigned_day ?? Math.max(day, w.planned_day ?? day)
  const when = (iso: string) => new Date(iso).toLocaleString(lang === 'tr' ? 'tr-TR' : 'en-GB', { dateStyle: 'short', timeStyle: 'short' })

  return (
    <div className="wo-detail">
      <p className="panel-title">{t('wo.detail_title', { id: w.work_order_id })}</p>
      <h2 className="wo-engine"><DayLink to={`/engines/${w.serial}`}>{w.serial}</DayLink> <StatusChip s={w.status} /></h2>
      <dl className="kv">
        <dt>{t('wo.col_aircraft')}</dt><dd>{w.aircraft_id ?? '–'}, {baseName(w.base_id)}</dd>
        <dt>{t('wo.col_source')}</dt><dd>{w.source === 'alert' && w.source_alert ? t('wo.from_alert', { alert: alertName(w.source_alert) }) : t(`wo.src.${w.source}` as Key)}</dd>
        <dt>{t('wo.col_created')}</dt><dd>{t('wo.day_n', { n: w.created_sim_day })}</dd>
        <dt>{t('wo.col_planned')}</dt><dd>{w.planned_day == null ? t('ed.not_planned') : t('wo.day_n', { n: w.planned_day })}</dd>
        <dt>{t('wo.kits')}</dt><dd>{w.kits.length ? w.kits.join(', ') : '–'}</dd>
        <dt>{t('wo.col_assigned')}</dt><dd>{w.assigned_bay ? t('wo.assignment', { bay: w.assigned_bay, n: w.assigned_day ?? '' }) : '–'}</dd>
        <dt>{t('wo.sim_now')}</dt><dd>{statusLabel(w.sim_status)}</dd>
      </dl>
      {w.overtaken && <p className="wo-overtaken">{t('wo.overtaken_text')}</p>}

      {active && (
        <div className="wo-actions">
          <p className="panel-title">{t('wo.actions')}</p>
          <div className="wo-assign">
            <label className="inline-field">{t('wo.bay')}
              <select value={bayV} onChange={(e) => setBay(Number(e.target.value))}>
                {Array.from({ length: w.capacity }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
              </select>
            </label>
            <label className="inline-field">{t('wo.day')}
              <input type="number" min={day} value={dayV} onChange={(e) => setAday(Number(e.target.value))} />
            </label>
            <button type="button" className="btn" disabled={busy} onClick={() => act('assign', { bay: bayV, day: dayV })}>
              {t(w.status === 'assigned' ? 'wo.reassign' : 'wo.assign')}</button>
            {w.status === 'assigned' && <button type="button" className="btn btn--primary" disabled={busy} onClick={() => act('complete')}>{t('wo.complete')}</button>}
          </div>
        </div>
      )}
      <div className="wo-note">
        <label className="visually-hidden" htmlFor="wo-text">{t('wo.text_label')}</label>
        <input id="wo-text" type="text" maxLength={400} value={text} placeholder={t(active ? 'wo.text_ph' : 'wo.note_ph')} onChange={(e) => setText(e.target.value)} />
        <button type="button" className="btn" disabled={busy || !text.trim()} onClick={() => act('note', { detail: text })}>{t('wo.add_note')}</button>
        {active && <button type="button" className="btn btn--danger" disabled={busy || !text.trim()} onClick={() => act('cancel', { detail: text })}>{t('wo.cancel')}</button>}
      </div>
      {err && <p className="wo-error" role="alert">{errorText(err)}</p>}

      <p className="panel-title">{t('wo.log')}</p>
      <ol className="wo-log">
        {w.log.map((x) => (
          <li key={x.log_id}>
            <span>{t(`wo.act.${x.action}` as Key)}{x.from_status && x.from_status !== x.to_status ? `: ${t(`wo.st.${x.from_status}`)} → ${t(`wo.st.${x.to_status}`)}` : ''}</span>
            {x.detail && <span className="wo-log-detail">{logDetail(x.detail, (bay, n) => t('wo.assignment', { bay, n }))}</span>}
            <span className="wo-log-meta">{t('wo.log_meta', { time: when(x.created_at), n: x.sim_day, role: t(`role.${x.role}_short`) })}</span>
          </li>
        ))}
      </ol>
    </div>
  )
}

export default function WorkOrders() {
  const [day] = useDay()
  const { t, lang } = useLang()
  const [params, setParams] = useSearchParams()
  const [filter, setFilter] = useState<WoStatus | ''>('')
  const [v, setV] = useState(0)
  const { data, error } = useApi<WorkOrderList>(`/work-orders?day=${day}&v=${v}`)
  const selected = Number(params.get('wo')) || null
  const select = (id: number) => setParams((p) => { const n = new URLSearchParams(p); n.set('wo', String(id)); return n })
  const rows = (data?.work_orders ?? []).filter((w) => !filter || w.status === filter)
  const overtaken = (data?.work_orders ?? []).filter((w) => w.overtaken).length

  return (
    <section className="screen">
      <div className="screen-head">
        <h1>{t('nav.work_orders')}</h1>
        <p>{t('wo.lead')}</p>
      </div>
      {error && <ErrorBox error={error} />}
      {!data && !error && <Skeleton rows={5} />}
      {data && (
        <>
          <p className="screen-sum">{t('wo.sum', { open: data.counts.open, assigned: data.counts.assigned, done: data.counts.completed })}
            {overtaken > 0 && <> {t('wo.sum_overtaken', { n: overtaken })}</>}</p>
          <div className="toolbar">
            <div className="segmented" role="group" aria-label={t('wo.filter')}>
              <button type="button" className="btn" aria-pressed={filter === ''} onClick={() => setFilter('')}>{t('wo.all', { n: data.work_orders.length })}</button>
              {STATUSES.map((s) => (
                <button key={s} type="button" className="btn" aria-pressed={filter === s} onClick={() => setFilter(s)}>{t(`wo.st.${s}`)} {data.counts[s]}</button>
              ))}
            </div>
            <div className="export">
              <button type="button" className="btn" disabled={data.work_orders.length === 0}
                onClick={() => downloadCsv(`nabiz-work-orders-day${data.day}-simulated.csv`, toCsv(workOrderCsvRows(rows, t, baseName, alertName), csvSeparator(lang)))}>{t('pl.csv')}</button>
            </div>
          </div>
          {data.work_orders.length === 0 ? (
            <div className="empty"><strong>{t('wo.none_title')}</strong>{t('wo.none_text')}</div>
          ) : (
            <div className="panels wo-layout">
              <div className="table-wrap flat">
                <table className="data wo-table">
                  <thead><tr><th>{t('wo.col_id')}</th><th>{t('common.engine')}</th><th>{t('wo.col_aircraft')}</th><th>{t('wo.col_source')}</th>
                    <th className="r">{t('wo.col_planned')}</th><th className="r">{t('wo.col_assigned')}</th><th>{t('common.status')}</th></tr></thead>
                  <tbody>
                    {rows.map((w) => (
                      <tr key={w.work_order_id} aria-current={w.work_order_id === selected ? 'true' : undefined}>
                        <td><button type="button" className="linkish" onClick={() => select(w.work_order_id)}>{t('wo.id', { id: w.work_order_id })}</button></td>
                        <td>{w.serial}</td>
                        <td>{w.aircraft_id ?? '–'}, {baseName(w.base_id)}</td>
                        <td>{w.source === 'alert' && w.source_alert ? alertName(w.source_alert) : t(`wo.src.${w.source}` as Key)}</td>
                        <td className="measured">{w.planned_day ?? '–'}</td>
                        <td className="r">{w.assigned_bay ? t('wo.assignment_short', { bay: w.assigned_bay, n: w.assigned_day ?? '' }) : '–'}</td>
                        <td><StatusChip s={w.status} />{w.overtaken && <span className="wo-flag">{t('wo.overtaken')}</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div>
                {selected ? <Detail key={selected} id={selected} day={day} onChange={() => setV((x) => x + 1)} />
                  : <p className="note-text">{t('wo.pick')}</p>}
              </div>
            </div>
          )}
          <p className="footnote">{t('wo.footnote')}</p>
        </>
      )}
    </section>
  )
}
