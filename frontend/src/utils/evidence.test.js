import test from 'node:test'
import assert from 'node:assert/strict'
import { findEvidence } from './evidence.js'

test('evidence resolves to the exact characters in the original request', () => {
  const original = 'Build a Modern shopping site.'
  const match = findEvidence(original, 'modern shopping')
  assert.deepEqual(match, { start: 8, end: 23 })
  assert.equal(original.slice(match.start, match.end), 'Modern shopping')
})

test('missing and fabricated evidence cannot be highlighted', () => {
  assert.equal(findEvidence('Build a website.', 'mobile app'), null)
  assert.equal(findEvidence('Build a website.', ''), null)
  assert.equal(findEvidence('', 'anything'), null)
})
