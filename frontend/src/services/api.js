/**
 * API client for communicating with the FastAPI backend.
 *
 * During local development, Vite proxies `/api/*` to `http://127.0.0.1:8000`.
 * Optionally, `VITE_API_BASE_URL` can override the base URL.
 */

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

async function requestJson(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    credentials: 'include',
    headers: {
      Accept: 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {}),
    },
  })

  let data = null
  try {
    data = await response.json()
  } catch {
    data = null
  }

  if (!response.ok) {
    const detail =
      (data && (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail))) ||
      `Backend responded with HTTP ${response.status}`
    const error = new Error(detail)
    error.status = response.status
    throw error
  }

  return data
}

export const getCurrentUser = () => requestJson('/api/auth/me')
export const signUp = (data) => requestJson('/api/auth/signup', { method: 'POST', body: JSON.stringify(data) })
export const signIn = (data) => requestJson('/api/auth/login', { method: 'POST', body: JSON.stringify(data) })
export const signOut = () => requestJson('/api/auth/logout', { method: 'POST' })
export const generatePrompt = (requirements) => requestJson('/api/brief/prompt', { method: 'POST', body: JSON.stringify({ requirements }) })
export const sendPromptChat = ({ originalRequest, requirements, history, message }) => requestJson('/api/clarifications/chat', { method: 'POST', body: JSON.stringify({ original_request: originalRequest, requirements, history: history.slice(-80), message }) })

/**
 * Check backend availability and configuration status.
 */
export function checkBackendHealth() {
  return requestJson('/api/health', { method: 'GET' })
}

/**
 * Analyse a raw client project request using Gemini + evidence validation.
 */
export function analyzeClientRequest({ clientRequest, mode }) {
  return requestJson('/api/analyze', {
    method: 'POST',
    body: JSON.stringify({
      client_request: clientRequest,
      mode,
    }),
  })
}

/**
 * Generate prioritised clarification questions for Unclear and Missing items.
 */
export function generateClarifications({
  originalRequest,
  mode,
  requirements,
  roundNumber,
  previousAnswers,
}) {
  return requestJson('/api/clarifications/generate', {
    method: 'POST',
    body: JSON.stringify({
      original_request: originalRequest,
      mode,
      requirements,
      round_number: roundNumber,
      previous_answers: previousAnswers,
    }),
  })
}

/**
 * Apply user clarification answers, skips, or undecided flags and revalidate.
 */
export function applyClarifications({
  originalRequest,
  mode,
  requirements,
  answers,
}) {
  return requestJson('/api/clarifications/apply', {
    method: 'POST',
    body: JSON.stringify({
      original_request: originalRequest,
      mode,
      requirements,
      answers,
    }),
  })
}

/**
 * Generate the 10-section project brief and deliverables checklist.
 */
export function generateProjectBrief({
  originalRequest,
  mode,
  requirements,
  clarificationHistory,
}) {
  return requestJson('/api/brief/generate', {
    method: 'POST',
    body: JSON.stringify({
      original_request: originalRequest,
      mode,
      requirements,
      clarification_history: clarificationHistory,
    }),
  })
}
