import { test } from 'node:test'
import { strict as assert } from 'node:assert'
import { confirmedPrompt } from './prompt.js'

test('prompt includes only confirmed requirements grouped under headings', () => {
  const text = confirmedPrompt([
    { status: 'Confirmed', category: 'Features', requirement: 'Allow booking' },
    { status: 'Missing', category: 'Budget', requirement: 'Budget' },
    { status: 'Unclear', category: 'Features', requirement: 'Fast' },
  ])
  assert.match(text, /## Features\n- Allow booking/)
  assert.doesNotMatch(text, /Budget|Fast|confirmed/i)
})

test('clarified requirements use the explicit answer rather than the formerly uncertain label', () => {
  const text = confirmedPrompt([{ status: 'Confirmed', category: 'Payments', requirement: 'Payment gateway to be confirmed', source_type: 'user_clarification', user_answer: 'Use Stripe' }])
  assert.match(text, /Use Stripe/)
  assert.doesNotMatch(text, /to be confirmed/i)
})
