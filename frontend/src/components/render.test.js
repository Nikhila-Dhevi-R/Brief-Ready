import { test, after } from 'node:test'
import { strict as assert } from 'node:assert'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const server = await createServer({
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true },
  appType: 'custom',
})
after(() => server.close())
const { default: AnalysisDashboard } = await server.ssrLoadModule('/src/components/AnalysisDashboard.jsx')
const { default: RequirementsChecklist } = await server.ssrLoadModule('/src/components/RequirementsChecklist.jsx')
const { default: PromptChat } = await server.ssrLoadModule('/src/components/PromptChat.jsx')
const { default: Header } = await server.ssrLoadModule('/src/components/Header.jsx')

const analysis = {
  original_request: 'Build a modern shop.',
  requirements: [{ id: 'a', requirement: 'Shop', category: 'Scope', status: 'Confirmed', source_quote: 'shop', source_type: 'original_request', priority: 'high' }],
  vague_terms_detected: ['modern'], warnings: [],
  completeness: { confirmed_count: 1, unclear_count: 0, missing_count: 0, total_count: 1, score_percent: 100, guidance_note: 'Guidance only' },
}

test('analysis preserves the original wording and uses actual status counts', () => {
  const html = renderToStaticMarkup(React.createElement(AnalysisDashboard, { analysis }))
  assert.match(html, /Build a <mark class="vague-highlight">modern<\/mark> shop\./)
  assert.match(html, /100%/)
  assert.match(html, /1 Confirmed/)
})

test('checklist displays the original evidence and user response separately', () => {
  const withAnswer = { ...analysis, requirements: [{ ...analysis.requirements[0], user_answer: 'Include contact information' }] }
  const html = renderToStaticMarkup(React.createElement(RequirementsChecklist, { analysis: withAnswer, answerHistory: [], chatHistory: [], reviewed: {}, onToggle: () => {}, onClarify: () => {} }))
  assert.match(html, /Original wording/)
  assert.match(html, /Latest response/)
  assert.match(html, /Include contact information/)
  assert.match(html, /type="checkbox"/)
})

test('chat exposes the real connection state and existing message history', () => {
  const html = renderToStaticMarkup(React.createElement(PromptChat, { history: [{ role: 'user', content: 'Keep it simple' }], busy: false, error: '', onSend: () => {}, backendStatus: { state: 'error' } }))
  assert.match(html, /Backend offline/)
  assert.match(html, /Keep it simple/)
  assert.match(html, /Message BriefReady AI/)
})

test('header offers sign-in when signed out and hides it for a signed-in user', () => {
  const base = { backendStatus: { state: 'connected', data: { gemini_configured: true } }, savedDraftsCount: 0, showDrafts: false, onToggleDrafts: () => {}, onNewProject: () => {}, onSignIn: () => {}, authChecking: false }
  assert.match(renderToStaticMarkup(React.createElement(Header, { ...base, user: null })), /Sign in \/ Sign up/)
  assert.doesNotMatch(renderToStaticMarkup(React.createElement(Header, { ...base, user: { name: 'Alex' } })), /Sign in \/ Sign up/)
  assert.doesNotMatch(renderToStaticMarkup(React.createElement(Header, { ...base, user: null, authChecking: true })), /Sign in \/ Sign up/)
})
