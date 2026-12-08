import { test } from 'node:test'
import { strict as assert } from 'node:assert'
import { isReviewed, setReviewed } from './reviewState.js'
import { saveActiveSession, loadActiveSession, saveDraftToLibrary, listSavedDrafts } from './storage.js'

test('review marks are project data and become unchecked when a requirement changes', () => {
  const item = { id: 'one', requirement: 'Colour', status: 'Confirmed', user_answer: 'Blue' }
  const reviewed = setReviewed({}, item, true)
  assert.equal(isReviewed(reviewed, item), true)
  assert.equal(isReviewed(reviewed, { ...item, user_answer: 'Green' }), false)
  assert.equal(isReviewed(setReviewed(reviewed, item, false), item), false)
})

test('review marks saved by the earlier checklist remain visible', () => {
  const item = { id: 'one', requirement: 'Colour', category: 'Design', status: 'Confirmed', source_quote: null, source_type: 'user_clarification', user_answer: 'Blue', clarification_status: 'answered', ambiguity_reason: null }
  const oldFingerprint = JSON.stringify([item.requirement, item.category, item.status, item.source_quote, item.source_type, item.user_answer, item.clarification_status, item.ambiguity_reason])
  assert.equal(isReviewed({ one: oldFingerprint }, item), true)
})

test('review marks and clarification messages survive session and saved draft storage', () => {
  const values = new Map()
  globalThis.localStorage = { getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value) }
  const draft = { reviewedRequirements: { req1: 'fingerprint' }, chatHistory: [{ role: 'user', content: 'Blue' }], promptEdits: { key: 'requirements', text: 'My edited brief' } }
  saveActiveSession(draft)
  assert.deepEqual(loadActiveSession().reviewedRequirements, draft.reviewedRequirements)
  saveDraftToLibrary(draft)
  assert.deepEqual(listSavedDrafts()[0].chatHistory, draft.chatHistory)
  assert.deepEqual(listSavedDrafts()[0].reviewedRequirements, draft.reviewedRequirements)
  assert.deepEqual(loadActiveSession().promptEdits, draft.promptEdits)
  assert.deepEqual(listSavedDrafts()[0].promptEdits, draft.promptEdits)
})
