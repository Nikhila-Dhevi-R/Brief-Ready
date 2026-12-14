/**
 * Browser Local Storage helpers for BriefReady.
 *
 * Persists:
 * - Active project working draft (auto-saved)
 * - Saved project drafts library (save, return to, delete)
 * - Daily MVP analysis usage limit (5 analyses/day)
 */

export const DAILY_ANALYSIS_LIMIT = 5
export const MAX_CLARIFICATION_ROUNDS = 3

const ACTIVE_SESSION_KEY = 'briefready_active_session_v1'
const SAVED_DRAFTS_KEY = 'briefready_saved_drafts_v1'
const DAILY_USAGE_KEY = 'briefready_daily_usage_v1'
const PREFERRED_MODEL_KEY = 'briefready_preferred_model_v1'

function safeJsonParse(raw, fallback) {
  if (!raw) return fallback
  try {
    return JSON.parse(raw)
  } catch {
    return fallback
  }
}

function getTodayDateKey() {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

// --- Daily MVP Usage Counter (5 analyses/day) ---

export function getDailyUsageStatus() {
  const today = getTodayDateKey()
  const stored = safeJsonParse(localStorage.getItem(DAILY_USAGE_KEY), null)

  if (!stored || stored.date !== today) {
    return {
      date: today,
      used: 0,
      limit: DAILY_ANALYSIS_LIMIT,
      remaining: DAILY_ANALYSIS_LIMIT,
      canAnalyze: true,
    }
  }

  const used = Math.max(0, Number(stored.count) || 0)
  const remaining = Math.max(0, DAILY_ANALYSIS_LIMIT - used)

  return {
    date: today,
    used,
    limit: DAILY_ANALYSIS_LIMIT,
    remaining,
    canAnalyze: remaining > 0,
  }
}

export function incrementDailyUsage() {
  const current = getDailyUsageStatus()
  const nextCount = current.used + 1
  localStorage.setItem(
    DAILY_USAGE_KEY,
    JSON.stringify({ date: current.date, count: nextCount })
  )
  return getDailyUsageStatus()
}

// --- Active Workspace Auto-Save ---

export function loadActiveSession() {
  return safeJsonParse(localStorage.getItem(ACTIVE_SESSION_KEY), null)
}

export function saveActiveSession(sessionState) {
  localStorage.setItem(
    ACTIVE_SESSION_KEY,
    JSON.stringify({
      ...sessionState,
      updatedAt: new Date().toISOString(),
    })
  )
}

export function clearActiveSession() {
  localStorage.removeItem(ACTIVE_SESSION_KEY)
}

// --- Saved Drafts Library ---

export function listSavedDrafts() {
  const drafts = safeJsonParse(localStorage.getItem(SAVED_DRAFTS_KEY), [])
  return Array.isArray(drafts) ? drafts : []
}

export function saveDraftToLibrary(draft) {
  const drafts = listSavedDrafts()
  const now = new Date().toISOString()
  const draftId = draft.id || `draft_${Date.now()}`

  const entry = {
    ...draft,
    id: draftId,
    updatedAt: now,
  }

  const existingIndex = drafts.findIndex((item) => item.id === draftId)
  if (existingIndex >= 0) {
    drafts[existingIndex] = entry
  } else {
    drafts.unshift(entry)
  }

  localStorage.setItem(SAVED_DRAFTS_KEY, JSON.stringify(drafts))
  return entry
}

export function deleteDraftFromLibrary(draftId) {
  const next = listSavedDrafts().filter((item) => item.id !== draftId)
  localStorage.setItem(SAVED_DRAFTS_KEY, JSON.stringify(next))
  return next
}

// --- Preferred AI Model ---

export function loadPreferredModelId() {
  return localStorage.getItem(PREFERRED_MODEL_KEY) || ''
}

export function savePreferredModelId(modelId) {
  if (modelId) localStorage.setItem(PREFERRED_MODEL_KEY, modelId)
  else localStorage.removeItem(PREFERRED_MODEL_KEY)
}

