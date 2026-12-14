import React, { useEffect, useRef, useState } from 'react'

const ACTION_LABELS = {
  answered: 'Answered',
  skipped: 'Skipped',
  undecided: 'Undecided',
}

/**
 * Step 5 & 6: Clarification Assistant.
 * Presents one prioritised question at a time, tracks up to 3 rounds,
 * lets users answer/skip/mark undecided, and lets them review past answers.
 */
export default function ClarificationAssistant({
  analysis,
  questions,
  currentRound,
  maxRounds,
  answerHistory,
  unresolvedCount,
  isLoadingQuestions,
  isApplyingAnswers,
  errorMessage,
  validationNotes,
  onGenerateRound,
  onSubmitRoundAnswers,
  onProceedToBrief,
  chat,
}) {
  const [activeIndex, setActiveIndex] = useState(0)
  const [draftAnswers, setDraftAnswers] = useState({})
  const [answerError, setAnswerError] = useState('')
  const [editingHistoryId, setEditingHistoryId] = useState(null)
  const [editingHistoryText, setEditingHistoryText] = useState('')
  const answerRef = useRef(null)

  useEffect(() => {
    setActiveIndex(0)
    setDraftAnswers({})
    setAnswerError('')
  }, [questions])

  const activeQuestion = questions[activeIndex] || null
  const currentDraft = activeQuestion
    ? draftAnswers[activeQuestion.id] || { action: null, answer_text: '' }
    : null

  const updateQuestionDraft = (questionId, patch) => {
    setDraftAnswers((prev) => ({
      ...prev,
      [questionId]: {
        ...(prev[questionId] || { action: null, answer_text: '' }),
        ...patch,
      },
    }))
    setAnswerError('')
  }

  const handleRecordAndNext = (action) => {
    if (!activeQuestion) return
    const text = (currentDraft?.answer_text || '').trim()

    if (action === 'answered' && !text) {
      setAnswerError(
        'Please enter an answer, or choose Skip / Mark Undecided instead.'
      )
      return
    }

    const updatedDrafts = {
      ...draftAnswers,
      [activeQuestion.id]: {
        action,
        answer_text: action === 'answered' ? text : '',
      },
    }
    setDraftAnswers(updatedDrafts)
    setAnswerError('')

    if (activeIndex < questions.length - 1) {
      setActiveIndex((idx) => idx + 1)
    } else {
      // Final question in this round: build answer payload and apply updates
      const roundAnswers = questions
        .map((q) => {
          const entry = updatedDrafts[q.id]
          if (!entry || !entry.action) return null
          return {
            question_id: q.id,
            requirement_id: q.requirement_id,
            question: q.question,
            action: entry.action,
            answer_text:
              entry.action === 'answered' ? entry.answer_text : null,
            round_number: currentRound,
          }
        })
        .filter(Boolean)

      onSubmitRoundAnswers(roundAnswers)
    }
  }

  const handleApplyPartialNow = () => {
    const roundAnswers = questions
      .map((q) => {
        const entry = draftAnswers[q.id]
        if (!entry || !entry.action) return null
        return {
          question_id: q.id,
          requirement_id: q.requirement_id,
          question: q.question,
          action: entry.action,
          answer_text: entry.action === 'answered' ? entry.answer_text : null,
          round_number: currentRound,
        }
      })
      .filter(Boolean)

    if (roundAnswers.length > 0) {
      onSubmitRoundAnswers(roundAnswers)
    }
  }

  const handleSaveEditedHistory = (record) => {
    const trimmed = editingHistoryText.trim()
    if (!trimmed) return
    onSubmitRoundAnswers([
      {
        ...record,
        action: 'answered',
        answer_text: trimmed,
      },
    ])
    setEditingHistoryId(null)
    setEditingHistoryText('')
  }

  const answeredInRoundCount = questions.filter(
    (q) => draftAnswers[q.id]?.action
  ).length

  return (
    <section className="space-y-6">
      {/* Header & Round Controls */}
      <div className="rounded-2xl border border-sand bg-white/85 p-6 shadow-sm">
        <div className="flex flex-col gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-semibold text-mutedNavy">
                Clarification Assistant
              </h3>
              <span className="rounded-full border border-sand bg-champagne px-2.5 py-0.5 text-xs font-medium text-charcoal">
                Round {Math.min(currentRound, maxRounds)} of {maxRounds}
              </span>
            </div>
            <p className="mt-1 text-sm text-warmGrey">
              Answer one question at a time, skip, or mark undecided. Original
              client wording is never overwritten.
            </p>
            <p className="mt-2 text-xs font-medium text-warmGrey">{unresolvedCount} unresolved requirement{unresolvedCount === 1 ? '' : 's'}</p>
          </div>

          <div className="flex flex-wrap gap-3 rounded-xl bg-emerald-50 p-3 shadow-[0_8px_24px_rgba(16,185,129,0.18)]">
            {currentRound === 3 && questions.length === 0 && unresolvedCount > 0 && <p className="w-full text-sm font-semibold text-emerald-900">Would you like to answer an optional third round?</p>}
            {questions.length === 0 &&
              unresolvedCount > 0 &&
              currentRound <= maxRounds && (
                <button
                  type="button"
                  onClick={() => onGenerateRound(currentRound)}
                  disabled={isLoadingQuestions}
                  className="rounded-xl bg-emerald-800 px-6 py-3 text-sm font-bold text-white shadow-md hover:bg-emerald-900 disabled:opacity-50"
                >
                  {isLoadingQuestions
                    ? 'Generating Questions...'
                    : answerHistory.length === 0
                      ? 'Start Round 1 Questions'
                      : `Start Round ${currentRound} Questions`}
                </button>
              )}

            {activeQuestion ? <button
              type="button"
              onClick={() => {
                answerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
                answerRef.current?.focus({ preventScroll: true })
              }}
              className="rounded-lg bg-mutedNavy px-4 py-2 text-xs font-medium text-ivory transition-colors hover:bg-charcoal"
            >
              Answer the following questions below ↓
            </button> : !isLoadingQuestions && <button
              type="button"
              onClick={onProceedToBrief}
              className="rounded-lg bg-mutedNavy px-4 py-2 text-xs font-medium text-ivory transition-colors hover:bg-charcoal"
            >
              Continue to project brief →
            </button>}
          </div>
        </div>

        {errorMessage && (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-sand bg-blush/60 px-4 py-3 text-sm text-charcoal"
          >
            {errorMessage}
          </div>
        )}

        {validationNotes && validationNotes.length > 0 && (
          <div className="mt-4 rounded-lg border border-amber-200 bg-champagne/45 px-4 py-3 text-xs text-charcoal">
            <p className="font-semibold text-mutedNavy">Validation Updates</p>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              {validationNotes.map((note, idx) => (
                <li key={idx}>{note}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {analysis && <details className="clarify-context"><summary>Project context · {unresolvedCount} unresolved</summary><div className="clarify-context-grid"><div><span className="eyebrow-label">ORIGINAL REQUEST</span><p>{analysis.original_request}</p></div><div><span className="eyebrow-label">OPEN DECISIONS</span><ul>{analysis.requirements.filter(item => item.status !== 'Confirmed').map(item => <li key={item.id}><span>{item.status}</span> {item.requirement}</li>)}</ul></div></div></details>}
      {/* Active Single-Question Card */}
      {activeQuestion && (
        <div className="question-card rounded-2xl border border-sand bg-white/95 p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-warmGrey">
            <span>
              Question {activeIndex + 1} of {questions.length} (Round{' '}
              {currentRound})
            </span>
            <div className="flex items-center gap-2">
              <span className="rounded-full border border-sand bg-ivory px-2.5 py-0.5 text-mutedNavy">
                Target: {activeQuestion.target_status}
              </span>
              <span className="uppercase">{activeQuestion.priority}</span>
            </div>
          </div>

          <div className="question-progress" role="progressbar" aria-label="Questions answered in this round" aria-valuemin={0} aria-valuemax={questions.length} aria-valuenow={answeredInRoundCount}><span style={{width:`${questions.length ? answeredInRoundCount / questions.length * 100 : 0}%`}} /></div>

          <h4 className="mt-3 text-lg font-semibold text-mutedNavy">
            {activeQuestion.question}
          </h4>
          <p className="mt-1.5 text-sm text-warmGrey">
            {activeQuestion.why_it_matters}
          </p>

          {/* Optional AI-Suggested Examples (never auto-confirmed) */}
          {activeQuestion.suggested_options &&
            activeQuestion.suggested_options.length > 0 && (
              <div className="mt-4 space-y-1.5">
                <p className="text-xs font-medium text-warmGrey">
                  AI suggestions (click to populate, edit as needed — never
                  auto-confirmed):
                </p>
                <div className="flex flex-wrap gap-2">
                  {activeQuestion.suggested_options.map((opt) => (
                    <button
                      key={opt}
                      type="button"
                      onClick={() =>
                        updateQuestionDraft(activeQuestion.id, {
                          answer_text: opt,
                        })
                      }
                      className="rounded-full border border-sand bg-linen px-3 py-1 text-xs text-charcoal transition-colors hover:bg-champagne/60"
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              </div>
            )}

          <div className="mt-4">
            <label
              htmlFor={`clarify-input-${activeQuestion.id}`}
              className="block text-xs font-medium text-mutedNavy"
            >
              Your clarification (stored separately from the client&apos;s
              original request)
            </label>
            <textarea
              ref={answerRef}
              id={`clarify-input-${activeQuestion.id}`}
              rows={3}
              value={currentDraft?.answer_text || ''}
              onChange={(e) =>
                updateQuestionDraft(activeQuestion.id, {
                  answer_text: e.target.value,
                })
              }
              placeholder="Type your clarification or decision here..."
              className="mt-1.5 w-full rounded-xl border border-sand bg-ivory p-3 text-sm text-charcoal focus:border-amberMuted focus:outline-none focus:ring-2 focus:ring-champagne"
            />
            {answerError && (
              <p className="mt-1.5 text-xs text-rose-700">{answerError}</p>
            )}
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={activeIndex === 0}
                onClick={() => setActiveIndex((idx) => Math.max(0, idx - 1))}
                className="rounded-lg border border-sand bg-ivory px-3 py-2 text-xs font-medium text-charcoal hover:bg-linen disabled:opacity-40"
              >
                ← Previous
              </button>
              {answeredInRoundCount > 0 && activeIndex < questions.length - 1 && (
                <button
                  type="button"
                  disabled={isApplyingAnswers}
                  onClick={handleApplyPartialNow}
                  className="rounded-lg border border-sand bg-linen px-3 py-2 text-xs font-medium text-mutedNavy hover:bg-champagne/60"
                >
                  Save {answeredInRoundCount} &amp; Finish Round
                </button>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={isApplyingAnswers}
                onClick={() => handleRecordAndNext('skipped')}
                className="rounded-lg border border-sand bg-ivory px-3.5 py-2 text-xs font-medium text-warmGrey hover:bg-linen"
              >
                Skip
              </button>
              <button
                type="button"
                disabled={isApplyingAnswers}
                onClick={() => handleRecordAndNext('undecided')}
                className="rounded-lg border border-sand bg-blush/50 px-3.5 py-2 text-xs font-medium text-charcoal hover:bg-blush"
              >
                Mark Undecided
              </button>
              <button
                type="button"
                disabled={isApplyingAnswers}
                onClick={() => handleRecordAndNext('answered')}
                className="rounded-lg bg-mutedNavy px-4 py-2 text-xs font-medium text-ivory hover:bg-charcoal disabled:opacity-50"
              >
                {activeIndex === questions.length - 1
                  ? isApplyingAnswers
                    ? 'Saving...'
                    : 'Save & Validate Round'
                  : 'Save Answer & Next →'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Empty / Completed Round Guidance */}
      {!activeQuestion && (
        <div className="rounded-xl border border-sand bg-linen/60 p-6 text-sm text-charcoal">
          {unresolvedCount === 0 ? (
            <p>
              All identified requirements have been clarified! You can review
              your responses below or generate your project brief now.
            </p>
          ) : currentRound > maxRounds ? (
            <p>
              You have completed the maximum {maxRounds} clarification rounds
              for this project. Remaining items stay clearly marked as{' '}
              <strong>&ldquo;To be confirmed&rdquo;</strong> in your brief.
            </p>
          ) : (
            <p>
              {unresolvedCount} item(s) remain Unclear or Missing. Click{' '}
              <strong>
                {answerHistory.length === 0
                  ? 'Start Round 1 Questions'
                  : `Start Round ${currentRound} Questions`}
              </strong>{' '}
              above, or proceed directly to generate your project brief.
            </p>
          )}
        </div>
      )}

      <div className="space-y-3"><p className="text-sm text-slate-600">For more information, use the chatbot below.</p>{chat}</div>

      {/* Review Previously Answered / Skipped / Undecided Questions */}
      {answerHistory.length > 0 && (
        <div className="rounded-2xl border border-sand bg-white/85 p-6 shadow-sm">
          <h4 className="text-sm font-semibold text-mutedNavy">
            Clarification History ({answerHistory.length})
          </h4>
          <p className="mt-1 text-xs text-warmGrey">
            Review or update any previous answer. Unanswered items remain marked
            as &ldquo;To be confirmed&rdquo;.
          </p>

          <div className="mt-4 space-y-3">
            {answerHistory.map((item) => {
              const isEditing = editingHistoryId === item.question_id
              return (
                <div
                  key={`${item.question_id}_${item.round_number}`}
                  className="rounded-xl border border-sand bg-ivory p-4 text-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs text-warmGrey">
                      Round {item.round_number} ·{' '}
                      <strong className="text-mutedNavy">
                        {ACTION_LABELS[item.action] || item.action}
                      </strong>
                    </span>

                    {!isEditing && (
                      <button
                        type="button"
                        onClick={() => {
                          setEditingHistoryId(item.question_id)
                          setEditingHistoryText(item.answer_text || '')
                        }}
                        className="text-xs font-medium text-mutedNavy underline hover:text-charcoal"
                      >
                        Edit answer
                      </button>
                    )}
                  </div>

                  <p className="mt-1 font-medium text-charcoal">
                    {item.question}
                  </p>

                  {isEditing ? (
                    <div className="mt-2 space-y-2">
                      <input
                        type="text"
                        value={editingHistoryText}
                        onChange={(e) => setEditingHistoryText(e.target.value)}
                        className="w-full rounded-lg border border-sand bg-white px-3 py-2 text-sm text-charcoal focus:border-amberMuted focus:outline-none"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => handleSaveEditedHistory(item)}
                          className="rounded-lg bg-mutedNavy px-3 py-1.5 text-xs font-medium text-ivory"
                        >
                          Update Answer
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingHistoryId(null)}
                          className="rounded-lg border border-sand bg-white px-3 py-1.5 text-xs text-warmGrey"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <p className="mt-1.5 text-xs text-warmGrey">
                      {item.answer_text
                        ? `Clarification: ${item.answer_text}`
                        : 'Status: To be confirmed'}
                    </p>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      )}
    </section>
  )
}

