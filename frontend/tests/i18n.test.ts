// Çeviri bütünlüğü: node --test (Node 24, ek kütüphane yok). TypeScript eksik anahtarı zaten derlemede yakalar;
// bu test boş metin, yer tutucu uyuşmazlığı, çevrilmeden kalmış metin ve koda gömülü İngilizce metni arar.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { en, tr, SAME_IN_BOTH } from '../src/i18n/messages.ts'

const EN = en as Record<string, string>
const TR = tr as Record<string, string>
const holes = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort()
const SRC = new URL('../src/', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1')

test('every English key has a Turkish text and vice versa', () => {
  const need = Object.keys(EN).filter((k) => !k.endsWith('_one'))
  assert.deepEqual(need.filter((k) => !(k in TR)), [], 'missing in tr')
  assert.deepEqual(Object.keys(TR).filter((k) => !(k in EN)), [], 'unknown keys in tr')
  for (const k of Object.keys(EN).filter((k) => k.endsWith('_one'))) assert.ok(k.slice(0, -4) in EN, `${k} has no base form`)
})

test('no empty texts and placeholders match', () => {
  for (const [k, v] of Object.entries(EN)) {
    assert.ok(v.trim(), `empty en ${k}`)
    const base = k.endsWith('_one') ? k.slice(0, -4) : k
    if (base in TR) {
      assert.ok(TR[base].trim(), `empty tr ${base}`)
      assert.deepEqual(holes(TR[base]), holes(v), `placeholders differ in ${k}`)
    }
  }
})

test('Turkish texts are actually translated', () => {
  const same = Object.keys(TR).filter((k) => TR[k] === EN[k] && !SAME_IN_BOTH.includes(k))
  assert.deepEqual(same, [], 'identical to English; translate or add to SAME_IN_BOTH')
})

test('every sensor and feature the API explains has a label', () => {
  const py = readFileSync(join(SRC, '../../src/nabiz/api/labels.py'), 'utf8')
  const dict = (name: string) => [...(new RegExp(`^${name} = \\{([\\s\\S]*?)\\n\\}`, 'm').exec(py)?.[1] ?? py.match(new RegExp(`^${name} = \\{([^}]*)\\}`, 'm'))?.[1] ?? '')
    .matchAll(/"(\w+)":/g)].map((m) => m[1])
  const sensors = dict('SENSORS'), plain = dict('PLAIN')
  assert.ok(sensors.length > 10 && plain.length > 5, 'could not read labels.py')
  for (const s of sensors) assert.ok(`sensor.${s}` in EN, `sensor.${s} missing`)
  for (const p of plain) assert.ok(`plain.${p}` in EN, `plain.${p} missing`)
})

test('every API error code has a translated text with the same placeholders', () => {
  const py = readFileSync(join(SRC, '../../src/nabiz/errors.py'), 'utf8')
  const block = /^MESSAGES = \{([\s\S]*?)\n\}/m.exec(py)?.[1] ?? ''
  const codes = [...block.matchAll(/"([\w.]+)": "([^"]*)"/g)].map((m) => [m[1], m[2]])
  assert.ok(codes.length >= 10, 'could not read errors.py')
  for (const [code, template] of codes) {
    const key = `err.${code}`
    assert.ok(key in EN && key in TR, `${key} missing`)
    assert.deepEqual(holes(EN[key]), holes(template), `${key} placeholders differ from errors.py`)
  }
  for (const key of ['err.network', 'err.http']) assert.ok(key in EN && key in TR, `${key} missing`)
})

// Koda gömülü metin taraması: JSX metin düğümleri, erişilebilirlik öznitelikleri, cümle gibi görünen dizgiler
const ALLOWED = new Set(['NABIZ', 'NMCM', 'NMCS', 'uvicorn nabiz.api.main:app --app-dir src'])
function files(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((d) =>
    d.isDirectory() ? files(join(dir, d.name)) : d.name.endsWith('.tsx') ? [join(dir, d.name)] : [])
}

test('no hard-coded user-facing English in components', () => {
  const found: string[] = []
  for (const f of files(SRC)) {
    const code = readFileSync(f, 'utf8').split('\n').filter((l) => !l.trim().startsWith('//')).join('\n')
    const hits = [
      ...[...code.matchAll(/>([^<>{}\r\n]*[A-Za-z]{3,}[^<>{}\r\n]*)</g)].map((m) => m[1].trim()).filter((h) => !/[()=;?&|]|^[,:]|\s:\s/.test(h)),
      ...[...code.matchAll(/\b(?:aria-label|title|label|placeholder|alt)="([^"]*[A-Za-z]{3,}[^"]*)"/g)].map((m) => m[1]),
      ...[...code.matchAll(/['`]([A-Z][a-z]+(?: [A-Za-z]+)+)['`]/g)].map((m) => m[1]),
    ].filter((h) => h && !ALLOWED.has(h) && !/^[\w.-]+$/.test(h) && !h.includes('=>'))
    found.push(...hits.map((h) => `${f.slice(SRC.length)}: ${h}`))
  }
  assert.deepEqual(found, [])
})

// Terim tutarlılığı (Faz 6): oran her iki dilde "Mission Capable / göreve hazır" adını taşır, eski "readiness" adı kalmaz.
test('MC rate terminology is consistent in both languages', () => {
  assert.match(EN['kpi.readiness'], /^Mission Capable rate \(engine-related\)$/)
  assert.match(TR['kpi.readiness'], /^Göreve hazır oranı \(motor kaynaklı\)$/)
  const allowed = new Set(['app.title', 'ov.runway'])
  const stale = Object.entries(EN).filter(([k, v]) => !allowed.has(k) && /\breadiness\b/i.test(v))
  assert.deepEqual(stale.map(([k]) => k), [], 'old "readiness" wording in en')
  const staleTr = Object.entries(TR).filter(([k, v]) => !allowed.has(k) && /hazırlık\b/i.test(v))
  assert.deepEqual(staleTr.map(([k]) => k), [], 'old "hazırlık" wording in tr')
})

// Öncelikli uyarılar (B2): API'nin ürettiği her uyarı kodunun iki dilde metni var
test('every alert code has a text in both languages', () => {
  const py = readFileSync(join(SRC, '../../src/nabiz/api/alerts.py'), 'utf8')
  const block = /^SEVERITY = \{([\s\S]*?)\}/m.exec(py)?.[1] ?? ''
  const codes = [...block.matchAll(/"([\w.]+)": \d/g)].map((m) => m[1])
  assert.ok(codes.length >= 7, 'could not read alerts.py')
  for (const c of codes) assert.ok(`alert.${c}` in EN && `alert.${c}` in TR, `alert.${c} missing`)
})
