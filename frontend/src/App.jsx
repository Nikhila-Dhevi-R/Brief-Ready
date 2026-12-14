import React, { useCallback, useEffect, useRef, useState } from 'react'
import AnalysisDashboard from './components/AnalysisDashboard.jsx'
import BriefWorkspace from './components/BriefWorkspace.jsx'
import ClarificationAssistant from './components/ClarificationAssistant.jsx'
import Header, { BrandMark } from './components/Header.jsx'
import ModeSelector from './components/ModeSelector.jsx'
import RequestInput from './components/RequestInput.jsx'
import SavedDraftsPanel from './components/SavedDraftsPanel.jsx'
import { confirmedPrompt } from './utils/prompt.js'
import AuthPage from './components/AuthPage.jsx'
import PromptChat from './components/PromptChat.jsx'
import PromptDocument from './components/PromptDocument.jsx'
import RequirementsChecklist from './components/RequirementsChecklist.jsx'
import { setReviewed } from './utils/reviewState.js'
import {
  analyzeClientRequest,
  applyClarifications,
  checkBackendHealth,
  generateClarifications,
  generateProjectBrief,
  generatePrompt,
  sendPromptChat,
  getCurrentUser,
  signOut,
  getModelCatalog,
  compareModels,
  listProjects,
  createProject,
  getProject,
  updateProject,
  listProjectVersions,
  inviteProjectMember,
  addProjectProgress,
  getProjectHandover,
  downloadProjectHandoverPdf,
  joinTeamByCode,
  getModelPreference,
  saveModelPreference,
} from './services/api.js'
import {
  clearActiveSession,
  deleteDraftFromLibrary,
  getDailyUsageStatus,
  incrementDailyUsage,
  listSavedDrafts,
  loadActiveSession,
  MAX_CLARIFICATION_ROUNDS,
  saveActiveSession,
  saveDraftToLibrary,
  loadPreferredModelId,
  savePreferredModelId,
} from './utils/storage.js'
import ModelSettings from './components/ModelSettings.jsx'
import ModelComparison from './components/ModelComparison.jsx'
import ProjectDocumentation from './components/ProjectDocumentation.jsx'
import TeamCollaboration from './components/TeamCollaboration.jsx'
import LandingPage from './components/LandingPage.jsx'
import WorkspaceSidebar from './components/WorkspaceSidebar.jsx'

const WORKFLOW_STEPS = [
  { id: 'input', label: 'Mode & Request' },
  { id: 'analysis', label: 'Analysis' },
  { id: 'clarify', label: 'Clarify' },
  { id: 'brief', label: 'Brief & Checklist' },
]

export default function App() {
  const savedSession = loadActiveSession()

  const [activeStep, setActiveStep] = useState(
    savedSession?.activeStep === 'checklist' ? 'brief' : (savedSession?.activeStep || 'input')
  )
  const [draftId, setDraftId] = useState(savedSession?.draftId || null)
  const [selectedMode, setSelectedMode] = useState(
    savedSession?.mode || 'freelancer'
  )
  const [clientRequest, setClientRequest] = useState(
    savedSession?.clientRequest || ''
  )
  const [analysis, setAnalysis] = useState(savedSession?.analysis || null)
  const [clarificationRound, setClarificationRound] = useState(
    savedSession?.clarificationRound || 1
  )
  const [activeQuestions, setActiveQuestions] = useState(
    savedSession?.activeQuestions || []
  )
  const [answerHistory, setAnswerHistory] = useState(
    savedSession?.answerHistory || []
  )
  const [validationNotes, setValidationNotes] = useState(
    savedSession?.validationNotes || []
  )
  const [brief, setBrief] = useState(savedSession?.brief || null)
  const [briefGenerationCount, setBriefGenerationCount] = useState(
    savedSession?.briefGenerationCount || 0
  )
  const [
    hasPendingClarificationsSinceBrief,
    setHasPendingClarificationsSinceBrief,
  ] = useState(savedSession?.hasPendingClarificationsSinceBrief || false)

  const [savedDrafts, setSavedDrafts] = useState(() => listSavedDrafts())
  const [showDrafts, setShowDrafts] = useState(false)
  const [dailyUsage, setDailyUsage] = useState(() => getDailyUsageStatus())

  const [backendStatus, setBackendStatus] = useState({
    state: 'checking',
    data: null,
    error: null,
  })

  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [analyzeError, setAnalyzeError] = useState('')

  const [isLoadingQuestions, setIsLoadingQuestions] = useState(false)
  const [isApplyingAnswers, setIsApplyingAnswers] = useState(false)
  const [clarificationError, setClarificationError] = useState('')

  const [isGeneratingBrief, setIsGeneratingBrief] = useState(false)
  const [briefError, setBriefError] = useState('')
  const [showHero, setShowHero] = useState(true)
  const [user, setUser] = useState(null)
  const [authChecking, setAuthChecking] = useState(true)
  const [showAuth, setShowAuth] = useState(false)
  const [resumeAnalysis, setResumeAnalysis] = useState(false)
  const [promptText, setPromptText] = useState('')
  const [promptLoading, setPromptLoading] = useState(false)
  const [promptError, setPromptError] = useState('')
  const [promptCopied, setPromptCopied] = useState(false)
  const [promptEdits, setPromptEdits] = useState(savedSession?.promptEdits || null)
  const [editingPrompt, setEditingPrompt] = useState(false)
  const [chatHistory, setChatHistory] = useState(savedSession?.chatHistory || [])
  const [chatBusy, setChatBusy] = useState(false)
  const [chatError, setChatError] = useState('')
  const [reviewedRequirements, setReviewedRequirements] = useState(savedSession?.reviewedRequirements || {})
  const [finalView, setFinalView] = useState(savedSession?.activeStep === 'checklist' ? 'checklist' : 'brief')
  const projectVersion = useRef(0)
  const [modelCatalog, setModelCatalog] = useState(null)
  const [preferredModelId, setPreferredModelId] = useState(() => loadPreferredModelId())
  const [requestModelId, setRequestModelId] = useState('')
  const [showModelComparison, setShowModelComparison] = useState(false)
  const [centralProjects, setCentralProjects] = useState([])
  const [activeCentralProject, setActiveCentralProject] = useState(null)
  const [projectWorkspaceError, setProjectWorkspaceError] = useState('')
  const [joinCode, setJoinCode] = useState('')
  const [joinNotice, setJoinNotice] = useState('')
  const [isJoiningTeam, setIsJoiningTeam] = useState(false)
  const [showTeamCollaboration, setShowTeamCollaboration] = useState(false)
  const effectiveModelId = requestModelId || preferredModelId || modelCatalog?.default_model_id || undefined

  useEffect(() => { getCurrentUser().then((account) => { setUser(account); listProjects().then((result) => setCentralProjects(result.projects || [])).catch(() => setCentralProjects([])); getModelPreference().then((result) => { if (result.model_id) { setPreferredModelId(result.model_id); savePreferredModelId(result.model_id) } }).catch(() => { }) }).catch(() => setUser(null)).finally(() => setAuthChecking(false)) }, [])

  useEffect(() => {
    if (activeStep !== 'brief' || !analysis || !user) return
    let cancelled = false
    setPromptText('')
    setPromptError('')
    if (!analysis.requirements.some(item => item.status === 'Confirmed')) { setPromptLoading(false); return }
    setPromptLoading(true)
    generatePrompt(analysis.requirements, effectiveModelId).then(result => {
      if (!cancelled) setPromptText(result.prompt)
    }).catch(error => {
      if (!cancelled) { setPromptError(error.message); setPromptText(confirmedPrompt(analysis.requirements)) }
    }).finally(() => { if (!cancelled) setPromptLoading(false) })
    return () => { cancelled = true }
  }, [activeStep, analysis, user, effectiveModelId])

  const verifyBackend = useCallback(async () => {
    setBackendStatus({ state: 'checking', data: null, error: null })
    try {
      const data = await checkBackendHealth()
      setBackendStatus({ state: 'connected', data, error: null })
    } catch (err) {
      setBackendStatus({
        state: 'error',
        data: null,
        error: err.message || 'Unable to reach FastAPI backend.',
      })
    }
  }, [])

  useEffect(() => {
    verifyBackend()
  }, [verifyBackend])

  // Persist working session automatically in Browser Local Storage
  useEffect(() => {
    saveActiveSession({
      activeStep,
      draftId,
      mode: selectedMode,
      clientRequest,
      analysis,
      clarificationRound,
      activeQuestions,
      answerHistory,
      chatHistory,
      reviewedRequirements,
      promptEdits,
      validationNotes,
      brief,
      briefGenerationCount,
      hasPendingClarificationsSinceBrief,
    })
  }, [
    activeStep,
    draftId,
    selectedMode,
    clientRequest,
    analysis,
    clarificationRound,
    activeQuestions,
    answerHistory,
    chatHistory,
    reviewedRequirements,
    promptEdits,
    validationNotes,
    brief,
    briefGenerationCount,
    hasPendingClarificationsSinceBrief,
  ])

  const handleNewProject = () => {
    setActiveCentralProject(null)
    setShowTeamCollaboration(false)
    setReviewedRequirements({})
    setPromptEdits(null)
    setEditingPrompt(false)
    setFinalView('brief')
    projectVersion.current += 1
    setChatHistory([])
    setChatError('')
    clearActiveSession()
    setDraftId(null)
    setClientRequest('')
    setAnalysis(null)
    setClarificationRound(1)
    setActiveQuestions([])
    setAnswerHistory([])
    setValidationNotes([])
    setBrief(null)
    setBriefGenerationCount(0)
    setHasPendingClarificationsSinceBrief(false)
    setAnalyzeError('')
    setClarificationError('')
    setBriefError('')
    setActiveStep('input')
    setShowDrafts(false)
  }

  const handleSaveCurrentDraft = () => {
    const saved = saveDraftToLibrary({
      id: draftId,
      mode: selectedMode,
      clientRequest,
      analysis,
      clarificationRound,
      activeQuestions,
      answerHistory,
      chatHistory,
      reviewedRequirements,
      promptEdits,
      validationNotes,
      brief,
      briefGenerationCount,
      hasPendingClarificationsSinceBrief,
    })
    setDraftId(saved.id)
    setSavedDrafts(listSavedDrafts())
  }

  const handleLoadDraft = (draft) => {
    setReviewedRequirements(draft.reviewedRequirements || {})
    setPromptEdits(draft.promptEdits || null)
    setEditingPrompt(false)
    setFinalView('brief')
    projectVersion.current += 1
    setChatHistory(draft.chatHistory || [])
    setChatError('')
    setDraftId(draft.id)
    setSelectedMode(draft.mode || 'freelancer')
    setClientRequest(draft.clientRequest || '')
    setAnalysis(draft.analysis || null)
    setClarificationRound(draft.clarificationRound || 1)
    setActiveQuestions(draft.activeQuestions || [])
    setAnswerHistory(draft.answerHistory || [])
    setValidationNotes(draft.validationNotes || [])
    setBrief(draft.brief || null)
    setBriefGenerationCount(draft.briefGenerationCount || 0)
    setHasPendingClarificationsSinceBrief(
      Boolean(draft.hasPendingClarificationsSinceBrief)
    )
    setAnalyzeError('')
    setClarificationError('')
    setBriefError('')
    setActiveStep(
      draft.brief ? 'brief' : draft.analysis ? 'analysis' : 'input'
    )
    setShowDrafts(false)
  }

  const handleDeleteDraft = (idToDelete) => {
    const next = deleteDraftFromLibrary(idToDelete)
    setSavedDrafts(next)
    if (draftId === idToDelete) {
      setDraftId(null)
    }
  }

  const handleAnalyzeRequest = async (signedInUser = user) => {
    if (!signedInUser) { setResumeAnalysis(true); setShowAuth(true); return }
    const latestUsage = getDailyUsageStatus()
    setDailyUsage(latestUsage)
    if (!latestUsage.canAnalyze) {
      setAnalyzeError(
        `Daily MVP limit of ${latestUsage.limit} analyses reached. You can still edit, clarify, and copy existing drafts.`
      )
      return
    }

    setIsAnalyzing(true)
    setAnalyzeError('')

    try {
      const result = await analyzeClientRequest({
        clientRequest,
        mode: selectedMode,
        modelId: effectiveModelId,
      })
      projectVersion.current += 1
      setReviewedRequirements({})
      setPromptEdits(null)
      setEditingPrompt(false)
      setFinalView('brief')
      setChatHistory([])
      setChatError('')
      setAnalysis(result)
      setClarificationRound(1)
      setActiveQuestions([])
      setAnswerHistory([])
      setValidationNotes([])
      setBrief(null)
      setBriefGenerationCount(0)
      setHasPendingClarificationsSinceBrief(false)
      setDailyUsage(incrementDailyUsage())
      setActiveStep('analysis')
    } catch (err) {
      if (err.status === 401) { setUser(null); setResumeAnalysis(true); setShowAuth(true); return }
      setAnalyzeError(
        err.message || 'Analysis failed. Please check the backend and try again.'
      )
    } finally {
      setIsAnalyzing(false)
    }
  }

  const handleGenerateClarificationRound = async (roundNum, updatedAnalysis = analysis, previousAnswers = answerHistory) => {
    if (!analysis) return
    if (roundNum > MAX_CLARIFICATION_ROUNDS) {
      setClarificationError(
        `Maximum of ${MAX_CLARIFICATION_ROUNDS} clarification rounds reached.`
      )
      return
    }

    setIsLoadingQuestions(true)
    setClarificationError('')

    try {
      const res = await generateClarifications({
        originalRequest: updatedAnalysis.original_request,
        mode: updatedAnalysis.mode,
        requirements: updatedAnalysis.requirements,
        roundNumber: roundNum,
        previousAnswers,
        modelId: effectiveModelId,
      })
      setActiveQuestions(res.questions || [])
      setClarificationRound(res.round_number)
    } catch (err) {
      setClarificationError(
        err.message || 'Unable to generate clarification questions.'
      )
    } finally {
      setIsLoadingQuestions(false)
    }
  }

  const handleStartClarification = () => {
    setActiveStep('clarify')
    window.scrollTo({ top: 0, behavior: 'smooth' })
    if (
      activeQuestions.length === 0 &&
      clarificationRound <= MAX_CLARIFICATION_ROUNDS
    ) {
      handleGenerateClarificationRound(clarificationRound)
    }
  }

  const handleSubmitRoundAnswers = async (submittedAnswers) => {
    if (!analysis || !submittedAnswers || submittedAnswers.length === 0) return

    setIsApplyingAnswers(true)
    setClarificationError('')

    try {
      const result = await applyClarifications({
        originalRequest: analysis.original_request,
        mode: analysis.mode,
        requirements: analysis.requirements,
        answers: submittedAnswers,
      })

      setAnalysis((prev) => ({
        ...prev,
        original_request: result.original_request,
        requirements: result.requirements,
        completeness: result.completeness,
      }))
      setValidationNotes(result.validation_notes || [])

      setAnswerHistory((prev) => {
        const merged = [...prev]
        for (const ans of submittedAnswers) {
          const existingIdx = merged.findIndex(
            (item) => item.question_id === ans.question_id
          )
          if (existingIdx >= 0) {
            merged[existingIdx] = ans
          } else {
            merged.push(ans)
          }
        }
        return merged
      })

      // If we just completed the active round's questions, clear them and advance round counter
      const isActiveRoundSubmission = submittedAnswers.some((ans) =>
        activeQuestions.some((q) => q.id === ans.question_id)
      )
      if (isActiveRoundSubmission) {
        const remainingQuestions = activeQuestions.filter(q => !submittedAnswers.some(ans => ans.question_id === q.id))
        setActiveQuestions(remainingQuestions)
        if (!remainingQuestions.length) {
          const nextRound = Math.min(clarificationRound + 1, MAX_CLARIFICATION_ROUNDS + 1)
          setClarificationRound(nextRound)
          if (nextRound === 2 && result.requirements.some(item => item.status !== 'Confirmed')) {
            const combinedAnswers = [...answerHistory.filter(old => !submittedAnswers.some(item => item.question_id === old.question_id)), ...submittedAnswers]
            handleGenerateClarificationRound(nextRound, { ...analysis, requirements: result.requirements }, combinedAnswers)
          }
        }
      }

      if (briefGenerationCount > 0) {
        setHasPendingClarificationsSinceBrief(true)
      }
      return true
    } catch (err) {
      setClarificationError(
        err.message || 'Failed to apply clarification updates.'
      )
      return false
    } finally {
      setIsApplyingAnswers(false)
    }
  }

  const handleGenerateBrief = async () => {
    if (!analysis) return
    setIsGeneratingBrief(true)
    setBriefError('')

    try {
      const generated = await generateProjectBrief({
        originalRequest: analysis.original_request,
        mode: analysis.mode,
        requirements: analysis.requirements,
        clarificationHistory: answerHistory,
        modelId: effectiveModelId,
      })
      setBrief(generated)
      setBriefGenerationCount((count) => count + 1)
      setHasPendingClarificationsSinceBrief(false)
    } catch (err) {
      setBriefError(err.message || 'Unable to generate the project brief.')
    } finally {
      setIsGeneratingBrief(false)
    }
  }

  const buildCentralDocument = () => ({
    projectOverview: brief?.sections?.find((section) => section.title === 'Project overview')?.content || '',
    originalClientRequest: analysis?.original_request || clientRequest || '',
    confirmedRequirements: (analysis?.requirements || []).filter((item) => item.status === 'Confirmed'),
    unclearRequirements: (analysis?.requirements || []).filter((item) => item.status === 'Unclear'),
    missingInformation: (analysis?.requirements || []).filter((item) => item.status === 'Missing'),
    clarificationResponses: answerHistory || [],
    approvedBrief: brief || {},
    deliverablesChecklist: brief?.checklist || [],
    developmentProgress: [],
    technicalDecisions: [],
    pendingTasks: [],
    importantDiscussions: chatHistory || [],
  })

  const handleSaveCentralProject = async () => {
    setProjectWorkspaceError('')
    try {
      const title = brief?.project_title || clientRequest?.slice(0, 80) || 'Untitled project'
      const created = await createProject({ title, document: buildCentralDocument() })
      setCentralProjects((current) => [created, ...current.filter((item) => item.id !== created.id)])
      setActiveCentralProject(created)
    } catch (err) { setProjectWorkspaceError(err.message) }
  }

  const refreshCentralProjectsList = async () => {
    const result = await listProjects()
    const projects = result.projects || []
    setCentralProjects(projects)
    return projects
  }

  const refreshCentralProject = async (projectId) => {
    const refreshed = await getProject(projectId)
    setActiveCentralProject(refreshed)
    setCentralProjects((current) => [refreshed, ...current.filter((item) => item.id !== refreshed.id)])
    return refreshed
  }

  const handleJoinTeamWithCode = async () => {
    const trimmed = joinCode.trim()
    if (!trimmed) return
    setIsJoiningTeam(true)
    setProjectWorkspaceError('')
    setJoinNotice('')
    try {
      const joined = await joinTeamByCode(trimmed)
      setJoinCode('')
      const projects = await refreshCentralProjectsList()
      const firstSharedId = joined.projects?.[0]?.id || projects[0]?.id
      if (firstSharedId) {
        await refreshCentralProject(firstSharedId)
      }
      setJoinNotice(`Joined workspace "${joined.workspace_name}" as ${joined.role}.`)
    } catch (err) {
      setProjectWorkspaceError(err.message)
    } finally {
      setIsJoiningTeam(false)
    }
  }

  const unresolvedCount = analysis
    ? analysis.completeness.unclear_count + analysis.completeness.missing_count
    : 0

  const goToBrief = () => {
    setActiveStep('brief')
  }

  const promptKey = JSON.stringify(analysis?.requirements || [])
  const visiblePrompt = promptEdits ? promptEdits.text : promptText

  const handleChatMessage = async (message) => {
    if (!analysis || chatBusy) return false
    const version = projectVersion.current
    setChatBusy(true)
    setChatError('')
    try {
      const result = await sendPromptChat({ originalRequest: analysis.original_request, requirements: analysis.requirements, history: chatHistory, message, modelId: effectiveModelId })
      if (version !== projectVersion.current) return false
      setAnalysis(prev => JSON.stringify(prev.requirements) === JSON.stringify(result.requirements) ? prev : { ...prev, requirements: result.requirements, completeness: result.completeness })
      setChatHistory(prev => [...prev, { role: 'user', content: message }, { role: 'assistant', content: result.reply }])
      setActiveQuestions([])
      return true
    } catch (err) {
      if (version === projectVersion.current) setChatError(err.message || 'Unable to send your message. Please try again.')
      return false
    } finally { setChatBusy(false) }
  }

  useEffect(() => {
    getModelCatalog().then((catalog) => {
      setModelCatalog(catalog)
      const availableIds = new Set((catalog.models || []).map((model) => model.id))
      setPreferredModelId((current) => {
        const next = current && availableIds.has(current) ? current : (catalog.default_model_id || '')
        savePreferredModelId(next)
        return next
      })
    }).catch(() => setModelCatalog(null))
  }, [])

  // Effective model is derived near the model state declarations above.

  return (
    showAuth ? <AuthPage onBack={() => { setShowAuth(false); setResumeAnalysis(false) }} onSuccess={(account) => { setUser(account); setShowAuth(false); refreshCentralProjectsList().catch(() => setCentralProjects([])); getModelPreference().then((result) => { if (result.model_id) { setPreferredModelId(result.model_id); savePreferredModelId(result.model_id) } }).catch(() => { }); if (resumeAnalysis) handleAnalyzeRequest(account); setResumeAnalysis(false) }} /> : showHero ? <LandingPage onStart={() => { setShowHero(false); window.scrollTo(0, 0) }} onSignIn={() => { setResumeAnalysis(false); setShowAuth(true) }} user={user} authChecking={authChecking} /> :
      <div className="app-shell text-charcoal">
        <WorkspaceSidebar projects={centralProjects} activeProject={activeCentralProject} onNewProject={handleNewProject} onDrafts={() => setShowDrafts(v => !v)} draftCount={savedDrafts.length} user={user} onSignIn={() => { setResumeAnalysis(false); setShowAuth(true) }} onOpenProject={id => { if (id) refreshCentralProject(id).catch(err => setProjectWorkspaceError(err.message)); else setActiveCentralProject(null) }} />
        <div className="workspace-frame">
        <Header
          backendStatus={backendStatus}
          savedDraftsCount={savedDrafts.length}
          showDrafts={showDrafts}
          onToggleDrafts={() => setShowDrafts((v) => !v)}
          onNewProject={handleNewProject}
          user={user}
          authChecking={authChecking}
          onSignIn={() => { setResumeAnalysis(false); setShowAuth(true) }}
        />

        <main className="workspace">
          {showDrafts && (
            <SavedDraftsPanel
              drafts={savedDrafts}
              activeDraftId={draftId}
              onLoadDraft={handleLoadDraft}
              onDeleteDraft={handleDeleteDraft}
              onClose={() => setShowDrafts(false)}
            />
          )}

          {/* Workflow Stepper */}
          <div className="workspace-toolbar"><nav aria-label="BriefReady workflow steps" className="workflow">
            {WORKFLOW_STEPS.map((step, index) => {
              const disabled = step.id !== 'input' && !analysis
              const active = activeStep === step.id
              const done = Boolean(analysis) && index < WORKFLOW_STEPS.findIndex(item => item.id === activeStep)
              return (
                <React.Fragment key={step.id}>
                  <button
                    type="button"
                    disabled={disabled}
                    aria-current={active ? 'step' : undefined}
                    onClick={() => step.id === 'brief' ? goToBrief() : setActiveStep(step.id)}
                    className={`workflow-step ${active ? 'is-active' : ''} ${done ? 'is-done' : ''}`}
                  >
                    <span className="workflow-step-number">{done ? '✓' : index + 1}</span><span>{step.label}</span>
                  </button>
                  {index < WORKFLOW_STEPS.length - 1 && <span className="workflow-line" aria-hidden="true" />}</React.Fragment>
              )
            })}
          </nav><div className="workspace-profile">{authChecking ? 'Checking session…' : user ? <><span className="profile-initial">{user.name?.trim().charAt(0).toUpperCase()}</span><span className="workspace-profile-name">{user.name}</span><button className="underline workspace-signout" onClick={async () => { await signOut(); setUser(null); setCentralProjects([]); setActiveCentralProject(null); setShowTeamCollaboration(false); setJoinCode(''); setJoinNotice(''); setProjectWorkspaceError('') }}>Sign out</button></> : <span>Sign in when you’re ready to analyse</span>}{analysis && <button type="button" onClick={handleSaveCurrentDraft} className="header-button workspace-save">Save draft</button>}</div></div>

          {projectWorkspaceError && <p role="alert" className="mb-4 text-sm text-red-700">{projectWorkspaceError}</p>}
          {joinNotice && <p role="status" className="mb-4 text-sm font-medium text-emerald-800">{joinNotice}</p>}
          {user && !activeCentralProject && (
            <section className="mb-6 rounded-xl border border-sand bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-base font-semibold text-mutedNavy">Central project workspace</h3><p className="text-xs text-warmGrey">Keep your project details together and collaborate with your team.</p></div>{analysis && <button type="button" className="header-button header-button-primary" onClick={handleSaveCentralProject}>Save as central project</button>}</div>
              {centralProjects.length > 0 && <div className="mt-3 flex flex-wrap gap-2">{centralProjects.map((project) => <button key={project.id} type="button" className="header-button" onClick={() => refreshCentralProject(project.id)}>{project.title}</button>)}</div>}
              <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-sand pt-3">
                <input className="min-w-[220px] flex-1 rounded-lg border border-sand px-3 py-2 text-sm" placeholder="Enter team invitation code to join" value={joinCode} onChange={(e) => setJoinCode(e.target.value)} />
                <button type="button" className="header-button" disabled={isJoiningTeam || !joinCode.trim()} onClick={handleJoinTeamWithCode}>{isJoiningTeam ? 'Joining…' : 'Join team'}</button>
              </div>
            </section>
          )}

          {activeCentralProject && (
            <div className="mb-4"><button type="button" className="header-button header-button-primary" onClick={() => setShowTeamCollaboration((value) => !value)}>{showTeamCollaboration ? 'Close team collaboration' : 'Open team collaboration'}</button></div>
          )}

          {activeCentralProject && showTeamCollaboration && (
            <TeamCollaboration
              project={activeCentralProject}
              onClose={() => setShowTeamCollaboration(false)}
              onJoined={async (joined) => {
                await refreshCentralProjectsList()
                if (joined?.projects?.[0]?.id) {
                  await refreshCentralProject(joined.projects[0].id)
                }
              }}
              onProjectChanged={() => refreshCentralProject(activeCentralProject.id)}
            />
          )}

          {activeCentralProject && (
            <ProjectDocumentation
              project={activeCentralProject}
              onClose={() => setActiveCentralProject(null)}
              onUpdate={async (payload) => { await updateProject(activeCentralProject.id, payload); await refreshCentralProject(activeCentralProject.id) }}
              onProgress={async (payload) => { await addProjectProgress(activeCentralProject.id, payload); await refreshCentralProject(activeCentralProject.id) }}
              onInvite={async (payload) => inviteProjectMember(activeCentralProject.id, payload)}
              onLoadVersions={(id) => listProjectVersions(id)}
              onHandover={(id) => getProjectHandover(id)}
              onDownloadHandoverPdf={(id, markdown) => downloadProjectHandoverPdf(id, markdown)}
            />
          )}

          {/* Active Workflow Content */}
          {activeStep === 'input' && (
            <>
              <div className="workspace-intro"><div><span className="eyebrow-label">YOUR WORKSPACE / NEW REQUEST</span><h1>Let’s bring your project into focus.</h1><p>Start with the request you have. We’ll help you find the clarity you need.</p></div></div>

              <ModeSelector selectedMode={selectedMode} onSelectMode={setSelectedMode} />
              <ModelSettings
                catalog={modelCatalog}
                preferredModelId={preferredModelId}
                requestModelId={requestModelId}
                onPreferredChange={(modelId) => { setPreferredModelId(modelId); savePreferredModelId(modelId); saveModelPreference(modelId).catch(() => { }) }}
                onRequestChange={setRequestModelId}
                onCompare={() => setShowModelComparison(true)}
              />
              {showModelComparison && <ModelComparison catalog={modelCatalog} clientRequest={clientRequest} mode={selectedMode} onCompare={compareModels} onClose={() => setShowModelComparison(false)} />}
              <RequestInput
                clientRequest={clientRequest}
                onChangeRequest={setClientRequest}
                onAnalyze={() => handleAnalyzeRequest()}
                isAnalyzing={isAnalyzing}
                errorMessage={analyzeError}
                remainingDailyAnalyses={dailyUsage.remaining}
                dailyLimit={dailyUsage.limit}
                geminiConfigured={backendStatus.state === 'connected' ? backendStatus.data?.gemini_configured : undefined}
              />

            </>
          )}
          {activeStep === 'analysis' && analysis && (
            <AnalysisDashboard
              analysis={analysis}
              onStartClarification={handleStartClarification}
              onProceedToBrief={goToBrief}
            />
          )}
          {activeStep === 'clarify' && analysis && (
            <ClarificationAssistant
              analysis={analysis}
              questions={activeQuestions}
              currentRound={clarificationRound}
              maxRounds={MAX_CLARIFICATION_ROUNDS}
              answerHistory={answerHistory}
              unresolvedCount={unresolvedCount}
              isLoadingQuestions={isLoadingQuestions}
              isApplyingAnswers={isApplyingAnswers}
              errorMessage={clarificationError}
              validationNotes={validationNotes}
              onGenerateRound={handleGenerateClarificationRound}
              onSubmitRoundAnswers={handleSubmitRoundAnswers}
              onProceedToBrief={goToBrief}
              chat={<PromptChat history={chatHistory || []} busy={chatBusy} error={chatError} onSend={handleChatMessage} backendStatus={backendStatus} />}
            />
          )}
          {activeStep === 'brief' && analysis && (
            <BriefWorkspace
              brief={brief}
              analysis={analysis}
              answerHistory={answerHistory}
              onUpdateBrief={setBrief}
              onGenerateBrief={handleGenerateBrief}
              isGeneratingBrief={isGeneratingBrief}
              briefError={briefError}
              briefGenerationCount={briefGenerationCount}
              hasPendingClarificationsSinceBrief={hasPendingClarificationsSinceBrief}
              onSaveDraft={handleSaveCurrentDraft}
            />
          )}

          {/* Final checklist view, shown instead of brief when active step is 'checklist' */}
          {activeStep === 'checklist' && analysis && (
            <RequirementsChecklist
              analysis={analysis}
              answerHistory={answerHistory}
              chatHistory={chatHistory}
              reviewed={reviewedRequirements}
              onToggle={(item, checked) => setReviewedRequirements((previous) => setReviewed(previous, item, checked))}
              onClarify={handleStartClarification}
            />
          )}

          {/* Keep the brief's chat available independently of guided clarification. */}
          {activeStep === 'brief' && (
            <PromptChat
              history={chatHistory || []}
              busy={chatBusy}
              error={chatError}
              onSend={handleChatMessage}
              backendStatus={backendStatus}
            />
          )}
        </main>
        </div>
      </div>
  )
}
