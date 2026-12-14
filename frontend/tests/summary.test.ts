// Ekran başı cümle özetleri: saf fonksiyonlar, gerçek sözlükle (EN ve TR) test edilir.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { en, tr } from '../src/i18n/messages.ts'
import { drivers, engineSummary, joinList, type T } from '../src/summary.ts'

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
