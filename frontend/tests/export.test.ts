// Plan CSV dışa aktarma (B5): kaçış kuralları ve satır içeriği
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { en, tr } from '../src/i18n/messages.ts'
import { csvCell, csvSeparator, planCsvRows, toCsv } from '../src/export.ts'
import type { Plan } from '../src/api.ts'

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
