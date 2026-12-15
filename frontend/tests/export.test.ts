// Plan CSV dışa aktarma (B5): kaçış kuralları ve satır içeriği
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { en, tr } from '../src/i18n/messages.ts'
import { csvCell, csvSeparator, planCsvRows, toCsv, workOrderCsvRows, logDetail } from '../src/export.ts'
import type { Plan, WorkOrder } from '../src/api.ts'
import { HOME, initialRole } from '../src/role.ts'

const T = (dict: Record<string, string>) => (k: string, v?: Record<string, string | number>) =>
  (dict[k] ?? (en as Record<string, string>)[k]).replace(/\{(\w+)\}/g, (m, x: string) => (v && x in v ? String(v[x]) : m))

const plan: Plan = {
  day: 77, policy: 'optimized', horizon_days: 30, change_days: 3, note: '',
  capacity_load: {},
  removals: [{ engine_id: 'E1', serial: 'ESN-1', aircraft_id: 'AIR-03', base_id: 'AIR', planned_day: 80, days_left: 4.6,
    risk: 'Critical', predicted_mode: 'HPT', kits: ['HPT'], parts_risk_kits: ['HPT'], in_other_plan: true }],
}

test('cells with the separator, quotes or line breaks are quoted', () => {
  assert.equal(csvCell('a;b', ';'), '"a;b"')
  assert.equal(csvCell('a,b', ';'), 'a,b')
  assert.equal(csvCell('say "hi"', ','), '"say ""hi"""')
  assert.equal(csvCell(null, ','), '')
  assert.equal(toCsv([['a', 1], ['b', 2]], ','), 'a,1\r\nb,2\r\n')
})

test('plan rows carry the day, a whole-number bound and the simulated label in both languages', () => {
  for (const [dict, lang] of [[en, 'en'], [tr, 'tr']] as const) {
    const rows = planCsvRows(plan, T(dict as Record<string, string>) as never, (b) => `base ${b}`, (m) => m)
    assert.equal(rows.length, 2)
    assert.equal(rows[0].length, rows[1].length)
    assert.deepEqual(rows[1].slice(0, 7), [77, rows[1][1], 'ESN-1', 'AIR-03', 'base AIR', 80, 5])
    assert.equal(rows[1].at(-1), (dict as Record<string, string>)['csv.simulated'])
    assert.equal(csvSeparator(lang), lang === 'tr' ? ';' : ',')
  }
})

const wo: WorkOrder = {
  work_order_id: 7, engine_id: 'E1', serial: 'ESN-1', base_id: 'AIR', aircraft_id: 'AIR-03', source: 'alert',
  source_alert: 'engine.risk_up', created_sim_day: 77, planned_day: 80, kits: ['HPC', 'LPC'], assigned_bay: 2, assigned_day: 81,
  status: 'assigned', note: null, created_at: '2026-12-15T10:00:00Z', updated_at: '2026-12-15T10:05:00Z',
  sim_status: 'installed', overtaken: false,
}

test('work-order rows carry status, assignment and the simulated label in the chosen language', () => {
  const rows = workOrderCsvRows([wo], T(tr), (b) => `base ${b}`, (c) => `alert ${c}`)
  assert.equal(rows[0].length, rows[1].length)
  assert.deepEqual(rows[1].slice(0, 5), [7, 'ESN-1', 'AIR-03', 'base AIR', 'alert engine.risk_up'])
  assert.ok(rows[1].includes('Atandı') && rows[1].includes(2) && rows[1].includes(81) && rows[1].includes('HPC LPC'))
  assert.equal(rows[1].at(-1), 'simüle')
  assert.equal(workOrderCsvRows([{ ...wo, source: 'plan', source_alert: null }], T(en), String, String)[1][4], 'Recommended plan')
})

test('the demo role defaults to planner and only accepts known roles', () => {
  assert.equal(initialRole(null), 'planner')
  assert.equal(initialRole('manager'), 'manager')
  assert.equal(initialRole('admin'), 'planner')
  assert.deepEqual(HOME, { planner: '/', manager: '/summary' })
})

test('assignment log details are shown in the chosen language and other notes stay as written', () => {
  const fmt = (bay: number, day: number) => `hangar ${bay}, ${day}. gün`
  assert.equal(logDetail('bay 2, day 80', fmt), 'hangar 2, 80. gün')
  assert.equal(logDetail('bay 1, day 78: crew ready', fmt), 'hangar 1, 78. gün: crew ready')
  assert.equal(logDetail('parts late', fmt), 'parts late')
  assert.equal(logDetail(null, fmt), null)
})
