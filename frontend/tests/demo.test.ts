// Demo modu başlangıç değeri: adres parametresi kayıtlı değeri ezer, varsayılan kapalı.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { initialDemo } from '../src/demo.ts'

test('demo mode is off by default and remembers the stored choice', () => {
  assert.equal(initialDemo('', null), false)
  assert.equal(initialDemo('?day=7', '1'), true)
  assert.equal(initialDemo('', '0'), false)
})

test('the demo URL parameter overrides the stored choice', () => {
  assert.equal(initialDemo('?demo=1', '0'), true)
  assert.equal(initialDemo('?day=3&demo=0', '1'), false)
  assert.equal(initialDemo('?demo=yes', '1'), true)
})
