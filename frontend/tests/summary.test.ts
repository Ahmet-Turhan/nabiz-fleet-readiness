// Ekran başı cümle özetleri: saf fonksiyonlar, gerçek sözlükle (EN ve TR) test edilir.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { en, tr } from '../src/i18n/messages.ts'
import { bottleneck, drivers, engineSummary, joinList, partsSummary, planSummary, type T } from '../src/summary.ts'

// lang.ts'deki translate ile aynı kural: n=1 ise varsa "_one" biçimi
const make = (dict: Record<string, string>, locale: string): T => (key, vars) => {
  const n = vars?.n
  const k = typeof n === 'number' && `${key}_one` in dict && new Intl.PluralRules(locale).select(n) === 'one' ? `${key}_one` : key
  return (dict[k] ?? (en as Record<string, string>)[key]).replace(/\{(\w+)\}/g, (m, v: string) => (vars && v in vars ? String(vars[v]) : m))
}
const EN = make(en as Record<string, string>, 'en-US')
const TR = make(tr as Record<string, string>, 'tr-TR')

test('joinList joins with the language conjunction', () => {
  assert.equal(joinList(['a'], EN), 'a')
  assert.equal(joinList(['a', 'b'], EN), 'a and b')
  assert.equal(joinList(['a', 'b', 'c'], TR), 'a, b ve c')
})

test('drivers keeps only life-shortening signals, strongest first, one per sensor', () => {
  const r = [
    { name: 'EGT', shap: -2 }, { name: 'HPT', shap: -5 }, { name: 'EGT', shap: -6 }, { name: 'fan speed', shap: 3 },
  ]
  assert.deepEqual(drivers(r), ['EGT', 'HPT'])
  assert.deepEqual(drivers([{ name: 'x', shap: 1 }]), [])
})

test('engine summary states bound, median and drivers', () => {
  assert.equal(engineSummary({ lo: '19', mid: '35', drivers: ['EGT', 'HPT'] }, EN),
    'At the earliest, removal is due in 19 days; most likely in 35. Strongest signals shortening its life: EGT and HPT.')
  assert.match(engineSummary({ lo: '19', mid: '35', drivers: ['EGT'] }, EN), /Strongest signal shortening its life: EGT\.$/)
  assert.match(engineSummary({ lo: '19', mid: '35', drivers: [] }, TR), /Tahmini ömrü kısaltan bir sensör sinyali yok\.$/)
})

test('plan summary counts removals, parts risk and the busiest base', () => {
  assert.equal(planSummary({ total: 3, week: 2, partsRisk: 1, busiest: { base: 'Airlift', load: '40%' } }, EN),
    '3 removals planned in the next 30 days, 2 within the next 7. 1 of them is at parts risk. Busiest bays: Airlift, 40% loaded over the next 7 days.')
  assert.match(planSummary({ total: 1, week: 0, partsRisk: 0 }, EN), /^1 removal planned.*Kits are covered for all of them\.$/)
  assert.equal(planSummary({ total: 0, week: 0, partsRisk: 0 }, TR), 'Önümüzdeki 30 günde planlı söküm yok.')
})

test('parts summary covers stock, parts risk and depot', () => {
  assert.equal(partsSummary({ emptyKits: 0, kitTypes: 5, partsRisk: 0, inDepot: 1 }, EN),
    'Every kit type is in stock. No engine near removal is waiting on parts. 1 engine is in depot overhaul.')
  assert.equal(partsSummary({ emptyKits: 2, kitTypes: 5, partsRisk: 3, inDepot: 4 }, TR),
    '5 kit türünden 2 tanesi stokta yok. Sökümü yaklaşan 3 motorda parça riski var. 4 motor depoda revizyonda.')
})

test('engine summary states the status instead of a removal date when the engine is not installed', () => {
  assert.equal(engineSummary({ lo: '3', mid: '18', drivers: ['EGT'], status: 'In maintenance' }, EN),
    'In maintenance. Strongest signal shortening its life: EGT.')
})

test('bottleneck names the larger share of lost aircraft-days', () => {
  const pc = (v: number) => `${Math.round(v * 100)}%`
  assert.equal(bottleneck({ nmcm: 30, nmcs: 70 }, pc, EN),
    'Main bottleneck: supply. 70% of lost aircraft-days are spent waiting for spare engines (NMCS).')
  assert.match(bottleneck({ nmcm: 80, nmcs: 20 }, pc, EN), /^Main bottleneck: maintenance capacity\. 80%/)
  assert.equal(bottleneck({ nmcm: 0, nmcs: 0 }, pc, TR), 'Bu senaryoda uçak-gün kaybı yok.')
})
