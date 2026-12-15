// İş emri aç / mevcut iş emrine git (Faz 7, C1). Plan satırında ve motor ekranında kullanılır.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, postWorkOrder, type WorkOrder } from '../api'
import { useLang } from '../i18n/lang'
import { errorText, useDay } from '../lib'
import { useRole } from '../role'
import { DayLink } from '../ui'

export function WorkOrderButton({ serial, existing, source, alert }: { serial: string; existing?: WorkOrder; source: 'plan' | 'manual'; alert?: string | null }) {
  const { t } = useLang()
  const [day] = useDay()
  const { role } = useRole()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError>()
  if (existing) {
    return <DayLink className="wo-link" to={`/work-orders?wo=${existing.work_order_id}`}>{t('wo.existing', { id: existing.work_order_id, status: t(`wo.st.${existing.status}`) })}</DayLink>
  }
  async function create() {
    setBusy(true)
    setError(undefined)
    try {
      const wo = await postWorkOrder({ engine: serial, sim_day: day, role, source: alert ? 'alert' : source, source_alert: alert ?? null })
      navigate(`/work-orders?wo=${wo.work_order_id}${day ? `&day=${day}` : ''}`)
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError('http', String(e)))
      setBusy(false)
    }
  }
  return (
    <span className="wo-create">
      <button type="button" className="btn btn--small" disabled={busy} onClick={create}>{t('wo.create')}</button>
      {error && <span className="wo-error" role="alert">{errorText(error)}</span>}
    </span>
  )
}
