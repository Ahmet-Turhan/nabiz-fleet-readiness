// İş emri yardımcıları (Faz 7, C1)
import { useApi, type WorkOrder, type WorkOrderList } from './api'
import { maybe } from './i18n/lang'

/** Uyarı kodunun kısa adı (iş emri kaynağı olarak). */
export const alertName = (code: string) => maybe(`wo.alert.${code}`, code)

/** Bir günün açık/atanmış iş emirleri, ESN'ye göre. */
export function useActiveWorkOrders(day: number): Record<string, WorkOrder> {
  const { data } = useApi<WorkOrderList>(`/work-orders?day=${day}`)
  return Object.fromEntries((data?.work_orders ?? []).filter((w) => w.status === 'open' || w.status === 'assigned').map((w) => [w.serial, w]))
}
