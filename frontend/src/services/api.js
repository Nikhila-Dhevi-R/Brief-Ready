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
export const getModelCatalog = () => requestJson('/api/models')
export const getModelPreference = () => requestJson('/api/models/preference')
export const saveModelPreference = (modelId) => requestJson('/api/models/preference', { method: 'PUT', body: JSON.stringify({ model_id: modelId }) })
export const generatePrompt = (requirements, modelId) => requestJson('/api/brief/prompt', { method: 'POST', body: JSON.stringify({ requirements, model_id: modelId || undefined }) })
export const sendPromptChat = ({ originalRequest, requirements, history, message, modelId }) => requestJson('/api/clarifications/chat', { method: 'POST', body: JSON.stringify({ original_request: originalRequest, requirements, history: history.slice(-80), message, model_id: modelId || undefined }) })

/**
 * Check backend availability and configuration status.
 */
export function checkBackendHealth() {
  return requestJson('/api/health', { method: 'GET' })
}

/**
 * Analyse a raw client project request using Gemini + evidence validation.
 */
export function analyzeClientRequest({ clientRequest, mode, modelId }) {
  return requestJson('/api/analyze', {
    method: 'POST',
    body: JSON.stringify({ client_request: clientRequest, mode, model_id: modelId || undefined }),
  })
}

/**
 * Generate prioritised clarification questions for Unclear and Missing items.
 */
export function generateClarifications({ originalRequest, mode, requirements, roundNumber, previousAnswers, modelId }) {
  return requestJson('/api/clarifications/generate', {
    method: 'POST',
    body: JSON.stringify({ original_request: originalRequest, mode, requirements, round_number: roundNumber, previous_answers: previousAnswers, model_id: modelId || undefined }),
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
export function generateProjectBrief({ originalRequest, mode, requirements, clarificationHistory, modelId }) {
  return requestJson('/api/brief/generate', {
    method: 'POST',
    body: JSON.stringify({ original_request: originalRequest, mode, requirements, clarification_history: clarificationHistory, model_id: modelId || undefined }),
  })
}

/**
 * Compare multiple models based on client request and mode.
 */
export function compareModels({ clientRequest, mode, modelIds }) {
  return requestJson('/api/compare', {
    method: 'POST',
    body: JSON.stringify({ client_request: clientRequest, mode, model_ids: modelIds, include_clarifications: true }),
  })
}

export const listProjects = () => requestJson('/api/projects')
export const createProject = (data) => requestJson('/api/projects', { method: 'POST', body: JSON.stringify(data) })
export const getProject = (id) => requestJson(`/api/projects/${id}`)
export const updateProject = (id, data) => requestJson(`/api/projects/${id}`, { method: 'PUT', body: JSON.stringify(data) })
export const listProjectVersions = (id) => requestJson(`/api/projects/${id}/versions`)
export const inviteProjectMember = (id, data) => requestJson(`/api/projects/${id}/members`, { method: 'POST', body: JSON.stringify(data) })
export const addProjectProgress = (id, data) => requestJson(`/api/projects/${id}/progress`, { method: 'POST', body: JSON.stringify(data) })
export const getProjectHandover = (id) => requestJson(`/api/projects/${id}/handover`)

export async function downloadProjectHandoverPdf(id, markdown) {
  const response = await fetch(`${API_BASE_URL}/api/projects/${id}/handover/pdf`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      Accept: 'application/pdf',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ markdown: markdown || null }),
  })

  if (!response.ok) {
    let detail = `Backend responded with HTTP ${response.status}`
    try {
      const data = await response.json()
      if (data?.detail) {
        detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
      }
    } catch {
      // ignore non-JSON error body
    }
    const error = new Error(detail)
    error.status = response.status
    throw error
  }

  const disposition = response.headers.get('content-disposition') || ''
  const match = disposition.match(/filename="?([^"]+)"?/i)
  const filename = match ? match[1] : 'BriefReady_Project_Handover.pdf'
  const blob = await response.blob()
  return { blob, filename }
}

export const listWorkspaces = () => requestJson('/api/collaboration/workspaces')
export const createWorkspace = (data) => requestJson('/api/collaboration/workspaces', { method: 'POST', body: JSON.stringify(data) })
export const inviteWorkspaceMember = (workspaceId, data) => requestJson(`/api/collaboration/workspaces/${workspaceId}/invitations`, { method: 'POST', body: JSON.stringify(data) })
export const listWorkspaceInvitations = (workspaceId) => requestJson(`/api/collaboration/workspaces/${workspaceId}/invitations`)
export const revokeWorkspaceInvitation = (workspaceId, invitationId) => requestJson(`/api/collaboration/workspaces/${workspaceId}/invitations/${invitationId}/revoke`, { method: 'POST' })
export const acceptWorkspaceInvitation = (code) => requestJson(`/api/collaboration/invitations/${encodeURIComponent(code)}/accept`, { method: 'POST' })
export const joinTeamByCode = (code) => requestJson('/api/collaboration/join', { method: 'POST', body: JSON.stringify({ code }) })
export const listWorkspaceMembers = (workspaceId) => requestJson(`/api/collaboration/workspaces/${workspaceId}/members`)
export const updateWorkspaceMemberRole = (workspaceId, userId, role) => requestJson(`/api/collaboration/workspaces/${workspaceId}/members/${userId}`, { method: 'PATCH', body: JSON.stringify({ role }) })
export const removeWorkspaceMember = (workspaceId, userId) => requestJson(`/api/collaboration/workspaces/${workspaceId}/members/${userId}`, { method: 'DELETE' })
export const addProjectToWorkspace = (workspaceId, projectId) => requestJson(`/api/collaboration/workspaces/${workspaceId}/projects`, { method: 'POST', body: JSON.stringify({ project_id: projectId }) })
export const listProjectDiscussions = (projectId) => requestJson(`/api/collaboration/projects/${projectId}/discussions`)
export const createProjectDiscussion = (projectId, data) => requestJson(`/api/collaboration/projects/${projectId}/discussions`, { method: 'POST', body: JSON.stringify(data) })
export const addDiscussionMessage = (discussionId, data) => requestJson(`/api/collaboration/discussions/${discussionId}/messages`, { method: 'POST', body: JSON.stringify(data) })
export const resolveDiscussion = (discussionId) => requestJson(`/api/collaboration/discussions/${discussionId}/resolve`, { method: 'POST' })
export const convertDiscussion = (discussionId, data) => requestJson(`/api/collaboration/discussions/${discussionId}/convert`, { method: 'POST', body: JSON.stringify(data) })
export const listProjectChanges = (projectId) => requestJson(`/api/collaboration/projects/${projectId}/changes`)
export const decideProjectChange = (changeId, decision) => requestJson(`/api/collaboration/changes/${changeId}/${decision}`, { method: 'POST' })
export const listProjectTasks = (projectId) => requestJson(`/api/collaboration/projects/${projectId}/tasks`)
export const createProjectTask = (projectId, data) => requestJson(`/api/collaboration/projects/${projectId}/tasks`, { method: 'POST', body: JSON.stringify(data) })
export const updateProjectTask = (taskId, status) => requestJson(`/api/collaboration/tasks/${taskId}`, { method: 'PATCH', body: JSON.stringify({ status }) })
export const listNotifications = () => requestJson('/api/collaboration/notifications')
export const markNotificationRead = (id) => requestJson(`/api/collaboration/notifications/${id}/read`, { method: 'POST' })
