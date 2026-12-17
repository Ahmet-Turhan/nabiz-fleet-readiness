// Günlük brifing: rota, filo özetindeki bağlantı, A4 dikey yazdırma sayfası ve iki dilde metinler.
// Bileşen React'sız test edilemediği için yapı kaynak dosyalardan doğrulanır.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { en, tr } from '../src/i18n/messages.ts'

const src = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

test('briefing has a route and a link on the fleet overview that opens the print dialog', () => {
  assert.match(src('App.tsx'), /<Route path="\/briefing" element={<Briefing \/>} \/>/)
  assert.match(src('pages/Overview.tsx'), /href={`\/briefing\?day=\${day}&print=1`} target="_blank"/)
  assert.match(src('pages/Briefing.tsx'), /params\.get\('print'\) === '1'/)
})

test('briefing prints on one A4 portrait page while the plan keeps its landscape page', () => {
  const css = src('styles/app.css')
  assert.match(css, /\.briefing \{ page: brief; \}/)
  assert.match(css, /@page brief \{ size: A4 portrait;/)
  assert.match(css, /@page \{ size: A4 landscape;/)
})

test('briefing texts exist in both languages with the same placeholders', () => {
  const keys = Object.keys(en).filter((k) => k.startsWith('br.'))
  assert.ok(keys.length >= 20)
  const holes = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort()
  for (const k of keys) assert.deepEqual(holes((tr as Record<string, string>)[k]), holes((en as Record<string, string>)[k]), k)
})
