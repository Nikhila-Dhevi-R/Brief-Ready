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
} from './utils/storage.js'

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

  useEffect(() => { getCurrentUser().then(setUser).catch(() => setUser(null)).finally(() => setAuthChecking(false)) }, [])

  useEffect(() => {
    if (activeStep !== 'brief' || !analysis || !user) return
    let cancelled = false
    setPromptText('')
    setPromptError('')
    if (!analysis.requirements.some(item => item.status === 'Confirmed')) { setPromptLoading(false); return }
    setPromptLoading(true)
    generatePrompt(analysis.requirements).then(result => {
      if (!cancelled) setPromptText(result.prompt)
    }).catch(error => {
      if (!cancelled) { setPromptError(error.message); setPromptText(confirmedPrompt(analysis.requirements)) }
    }).finally(() => { if (!cancelled) setPromptLoading(false) })
    return () => { cancelled = true }
  }, [activeStep, analysis, user])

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

  const handleGenerateClarificationRound = async (roundNum) => {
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
        originalRequest: analysis.original_request,
        mode: analysis.mode,
        requirements: analysis.requirements,
        roundNumber: roundNum,
        previousAnswers: answerHistory,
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
        if (!remainingQuestions.length) setClarificationRound((r) => Math.min(r + 1, MAX_CLARIFICATION_ROUNDS + 1))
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
      const result = await sendPromptChat({ originalRequest: analysis.original_request, requirements: analysis.requirements, history: chatHistory, message })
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

  return (
    showAuth ? <AuthPage onBack={() => { setShowAuth(false); setResumeAnalysis(false) }} onSuccess={(account) => { setUser(account); setShowAuth(false); if (resumeAnalysis) handleAnalyzeRequest(account); setResumeAnalysis(false) }} /> : showHero ? <div className="hero-page"><nav className="hero-nav"><BrandMark /><div className="hero-nav-actions">{!authChecking && !user && <button type="button" onClick={() => { setResumeAnalysis(false); setShowAuth(true) }}>Sign in / Sign up</button>}<button onClick={() => setShowHero(false)}>Explore BriefReady →</button></div></nav><main className="hero-main"><div className="hero-copy"><p className="hero-kicker">A clearer way to begin</p><h1>Less guesswork.<br/>More clarity<span>.</span></h1><p>Turn scattered client requests into briefs you can build with confidence.</p><button onClick={() => setShowHero(false)}>Explore BriefReady <span>→</span></button><small>AI-assisted insights. Human-led decisions.</small></div><div className="hero-art" role="img" aria-label="A request transformed into confirmed requirements, needs clarity and open decisions" /></main><section className="hero-bottom"><span>01 &nbsp; ANALYSE</span><span>02 &nbsp; CLARIFY</span><span>03 &nbsp; BUILD WITH CONFIDENCE</span></section></div> :
    <div className="app-shell text-charcoal">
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
        </nav><div className="workspace-profile">{authChecking ? 'Checking session…' : user ? <><span className="profile-initial">{user.name?.trim().charAt(0).toUpperCase()}</span><span>{user.name}</span><button className="underline" onClick={async () => { await signOut(); setUser(null) }}>Sign out</button></> : <span>Sign in when you’re ready to analyse</span>}{analysis && <button type="button" onClick={handleSaveCurrentDraft} className="header-button">Save draft</button>}</div></div>

        {/* Step 1 & 2: Landing Intro, Mode Selection, Client Request Input */}
        {activeStep === 'input' && (
          <div className="space-y-8 page-enter">
            <section className="workspace-hero"><div className="workspace-hero-copy"><div className="workspace-hero-eyebrow">Analyse &nbsp; / &nbsp; Clarify &nbsp; / &nbsp; Create</div><h2>From vague requests to crystal-clear briefs.</h2><p>Turn scattered project details into a clear, actionable brief—while keeping questions and decisions in view.</p></div><div className="workspace-hero-art" role="img" aria-label="Illustration of a project document with a checkmark" /></section>

            <ModeSelector
              selectedMode={selectedMode}
              onSelectMode={setSelectedMode}
            />

            <RequestInput
              clientRequest={clientRequest}
              onChangeRequest={setClientRequest}
              onAnalyze={() => { if (!authChecking) handleAnalyzeRequest() }}
              isAnalyzing={isAnalyzing}
              errorMessage={analyzeError}
              remainingDailyAnalyses={dailyUsage.remaining}
              dailyLimit={dailyUsage.limit}
              geminiConfigured={
                backendStatus.state === 'connected'
                  ? backendStatus.data?.gemini_configured
                  : undefined
              }
            />
          </div>
        )}

        {/* Step 4: Requirement Analysis Dashboard */}
        {activeStep === 'analysis' && analysis && (
          <div className="page-enter"><AnalysisDashboard
            analysis={analysis}
            onStartClarification={handleStartClarification}
            onProceedToBrief={goToBrief}
          /></div>
        )}

        {/* Step 5 & 6: Clarification Assistant */}
        {analysis && <div hidden={activeStep !== 'clarify'} className="clarify-workspace page-enter"><details className="guided-panel" open><summary>Guided clarification questions</summary><ClarificationAssistant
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
          /></details><section aria-label="Further clarification"><p className="mb-3 text-sm text-warmGrey">For further information or additional details, use the chatbot below.</p><PromptChat history={chatHistory} busy={chatBusy} error={chatError} onSend={handleChatMessage} backendStatus={backendStatus} /></section></div>}

        {/* Step 7 & 8: Editable Project Brief & Deliverables Checklist */}
        {activeStep === 'brief' && analysis && (
          <section className="page-enter"><div className="final-tabs" role="tablist" aria-label="Project review"><button role="tab" aria-selected={finalView === 'brief'} onClick={() => setFinalView('brief')}>Project brief</button><button role="tab" aria-selected={finalView === 'checklist'} onClick={() => setFinalView('checklist')}>Requirements checklist <span>{analysis.requirements.length}</span></button></div>{finalView === 'brief' ? <div className="document-panel"><div className="document-header"><div><span className="section-kicker">PROJECT DOCUMENT</span><h2>Your project prompt</h2><p>A detailed working prompt for your project.</p></div><div className="document-actions"><button className="header-button" disabled={promptLoading || (!visiblePrompt && !editingPrompt)} onClick={() => setEditingPrompt(value => !value)}>{editingPrompt ? 'Done editing' : 'Edit prompt'}</button><button className="header-button header-button-primary" disabled={promptLoading || !visiblePrompt} onClick={async () => { try { await navigator.clipboard.writeText(visiblePrompt); setPromptCopied(true); setTimeout(() => setPromptCopied(false), 2000) } catch { setPromptError('Clipboard unavailable; select and copy the prompt above.') } }}>{promptCopied ? 'Copied!' : 'Copy prompt'}</button></div></div>{promptError && <p role="alert" className="mt-3 text-sm text-red-700">Could not elaborate the prompt: {promptError} Showing your confirmed details instead.</p>}{promptEdits && promptEdits.key !== promptKey && <div className="document-update" role="status">Requirements have changed. Your edits are preserved and may not reflect the latest details. <button disabled={promptLoading || !promptText} onClick={() => { if (window.confirm('Replace your edited prompt with the newly generated version?')) { setPromptEdits(null); setEditingPrompt(false) } }}>Use updated prompt</button></div>}{editingPrompt && !promptLoading ? <><label className="sr-only" htmlFor="prompt-editor">Edit project prompt</label><textarea id="prompt-editor" className="prompt-editor" value={visiblePrompt || ''} onChange={event => setPromptEdits({ key: promptEdits?.key ?? promptKey, text: event.target.value })} /></> : <PromptDocument text={promptLoading && !promptEdits ? 'Writing your prompt…' : visiblePrompt || 'No confirmed details yet.'} />}<p className="document-notice">AI-generated briefs can include proposed details. Review the document before treating it as agreed project scope. Editing is saved with your current draft.</p></div> : <RequirementsChecklist analysis={analysis} answerHistory={answerHistory} chatHistory={chatHistory} reviewed={reviewedRequirements} onToggle={(item,checked) => setReviewedRequirements(previous => setReviewed(previous,item,checked))} onClarify={handleStartClarification} />}</section>
        )}
      </main>

      <footer className="mx-auto max-w-5xl px-4 pb-8 pt-2 text-center text-xs text-warmGrey sm:px-6">
        BriefReady MVP · Generated project briefs require human review before
        being treated as agreed project scope.
      </footer>
    </div>
  )
}
