import React, { useState } from 'react'

/**
 * Steps 7 & 8: Editable Project Brief, Deliverables Checklist, Copy actions,
 * and Local Storage draft saving.
 */
export default function BriefWorkspace({
  brief,
  onUpdateBrief,
  onGenerateBrief,
  isGeneratingBrief,
  briefError,
  briefGenerationCount,
  hasPendingClarificationsSinceBrief,
  onSaveDraft,
}) {
  const [copiedTarget, setCopiedTarget] = useState('')
  const [newChecklistTitle, setNewChecklistTitle] = useState('')
  const [draftSavedNotice, setDraftSavedNotice] = useState(false)

  const showCopied = (label) => {
    setCopiedTarget(label)
    setTimeout(() => setCopiedTarget(''), 2200)
  }

  const copyText = async (text, label) => {
    try {
      await navigator.clipboard.writeText(text)
      showCopied(label)
    } catch {
      // Fallback for non-HTTPS or restricted clipboard contexts
      const textarea = document.createElement('textarea')
      textarea.value = text
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
      showCopied(label)
    }
  }

  const handleCopyBrief = () => {
    if (!brief) return
    const formatted = [
      `# ${brief.project_title}`,
      `Mode: ${brief.mode === 'freelancer' ? 'Freelancer' : 'Small Development Team'}`,
      '',
      ...brief.sections.flatMap((sec, i) => [
        `## ${i + 1}. ${sec.title}`,
        sec.content,
        '',
      ]),
      '---',
      brief.human_review_notice,
    ].join('\n')
    copyText(formatted, 'brief')
  }

  const handleCopyChecklist = () => {
    if (!brief) return
    const formatted = [
      `# Deliverables Checklist — ${brief.project_title}`,
      '',
      ...brief.checklist.map(
        (item) =>
          `- [${item.completed ? 'x' : ' '}] ${item.title} (${item.category} · ${item.status_note})`
      ),
    ].join('\n')
    copyText(formatted, 'checklist')
  }

  const handleCopyQuestions = () => {
    if (!brief) return
    const questionsSection = brief.sections.find(
      (s) => s.title.toLowerCase() === 'client clarification questions'
    )
    const fallback =
      brief.clarification_questions_list &&
      brief.clarification_questions_list.length > 0
        ? brief.clarification_questions_list.map((q, idx) => `${idx + 1}. ${q}`).join('\n')
        : 'No remaining clarification questions.'
    const content = questionsSection ? questionsSection.content : fallback
    copyText(
      `# Client Clarification Questions — ${brief.project_title}\n\n${content}`,
      'questions'
    )
  }

  const handleSectionChange = (sectionId, nextContent) => {
    onUpdateBrief({
      ...brief,
      sections: brief.sections.map((sec) =>
        sec.id === sectionId ? { ...sec, content: nextContent } : sec
      ),
    })
  }

  const handleToggleChecklistItem = (itemId) => {
    onUpdateBrief({
      ...brief,
      checklist: brief.checklist.map((item) =>
        item.id === itemId ? { ...item, completed: !item.completed } : item
      ),
    })
  }

  const handleEditChecklistTitle = (itemId, title) => {
    onUpdateBrief({
      ...brief,
      checklist: brief.checklist.map((item) =>
        item.id === itemId ? { ...item, title } : item
      ),
    })
  }

  const handleDeleteChecklistItem = (itemId) => {
    onUpdateBrief({
      ...brief,
      checklist: brief.checklist.filter((item) => item.id !== itemId),
    })
  }

  const handleAddChecklistItem = (event) => {
    event.preventDefault()
    const trimmed = newChecklistTitle.trim()
    if (!trimmed || !brief) return
    onUpdateBrief({
      ...brief,
      checklist: [
        ...brief.checklist,
        {
          id: `chk_custom_${Date.now()}`,
          title: trimmed,
          category: 'Custom',
          completed: false,
          status_note: 'Confirmed',
        },
      ],
    })
    setNewChecklistTitle('')
  }

  const handleSaveLocally = () => {
    onSaveDraft()
    setDraftSavedNotice(true)
    setTimeout(() => setDraftSavedNotice(false), 2200)
  }

  if (!brief) {
    return (
      <section className="rounded-2xl border border-sand bg-white/85 p-8 text-center shadow-sm">
        <h3 className="text-lg font-semibold text-mutedNavy">
          Ready to Generate Your Structured Project Brief
        </h3>
        <p className="mx-auto mt-2 max-w-xl text-sm text-warmGrey">
          BriefReady builds your 10-section project brief and deliverables
          checklist strictly from confirmed client statements and your
          clarifications. Unresolved items stay marked as &ldquo;To be
          confirmed&rdquo;.
        </p>

        {briefError && (
          <div
            role="alert"
            className="mx-auto mt-4 max-w-xl rounded-lg border border-sand bg-blush/60 px-4 py-3 text-sm text-charcoal"
          >
            {briefError}
          </div>
        )}

        <button
          type="button"
          disabled={isGeneratingBrief}
          onClick={onGenerateBrief}
          className="mt-6 rounded-lg bg-mutedNavy px-6 py-2.5 text-sm font-medium text-ivory transition-colors hover:bg-charcoal disabled:opacity-50"
        >
          {isGeneratingBrief
            ? 'Generating Project Brief...'
            : 'Generate Project Brief & Checklist'}
        </button>
      </section>
    )
  }

  const completedCount = brief.checklist.filter((c) => c.completed).length

  return (
    <section className="space-y-6">
      {/* Human Review Notice */}
      <div className="rounded-xl border border-amber-200 bg-champagne/55 px-5 py-4 text-xs leading-relaxed text-charcoal">
        <strong className="text-mutedNavy">Important: </strong>
        {brief.human_review_notice}
      </div>

      {briefError && (
        <div
          role="alert"
          className="rounded-lg border border-sand bg-blush/60 px-4 py-3 text-sm text-charcoal"
        >
          {briefError}
        </div>
      )}

      {/* Top Action Toolbar */}
      <div className="rounded-2xl border border-sand bg-white/90 p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-[240px] flex-1">
            <label
              htmlFor="brief-project-title"
              className="block text-xs font-medium text-warmGrey"
            >
              Project Brief Title (Editable)
            </label>
            <input
              id="brief-project-title"
              type="text"
              value={brief.project_title}
              onChange={(e) =>
                onUpdateBrief({ ...brief, project_title: e.target.value })
              }
              className="mt-1 w-full rounded-lg border border-sand bg-ivory px-3 py-2 text-lg font-semibold text-mutedNavy focus:border-amberMuted focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap gap-2">
            {(hasPendingClarificationsSinceBrief ||
              briefGenerationCount === 0) && (
              <button
                type="button"
                disabled={isGeneratingBrief}
                onClick={onGenerateBrief}
                className="rounded-lg border border-amberMuted bg-champagne px-3.5 py-2 text-xs font-semibold text-charcoal hover:bg-champagne/80 disabled:opacity-50"
              >
                {isGeneratingBrief
                  ? 'Updating Brief...'
                  : 'Refresh Brief with Clarifications'}
              </button>
            )}

            <button
              type="button"
              onClick={handleSaveLocally}
              className="rounded-lg border border-sand bg-linen px-3.5 py-2 text-xs font-medium text-mutedNavy hover:bg-champagne/50"
            >
              {draftSavedNotice ? 'Saved Locally ✓' : 'Save Draft Locally'}
            </button>

            <button
              type="button"
              onClick={handleCopyBrief}
              className="rounded-lg bg-mutedNavy px-3.5 py-2 text-xs font-medium text-ivory hover:bg-charcoal"
            >
              {copiedTarget === 'brief' ? 'Copied Brief ✓' : 'Copy Complete Brief'}
            </button>

            <button
              type="button"
              onClick={handleCopyChecklist}
              className="rounded-lg border border-sand bg-ivory px-3.5 py-2 text-xs font-medium text-charcoal hover:bg-linen"
            >
              {copiedTarget === 'checklist' ? 'Copied Checklist ✓' : 'Copy Checklist'}
            </button>

            <button
              type="button"
              onClick={handleCopyQuestions}
              className="rounded-lg border border-sand bg-ivory px-3.5 py-2 text-xs font-medium text-charcoal hover:bg-linen"
            >
              {copiedTarget === 'questions'
                ? 'Copied Questions ✓'
                : 'Copy Clarification Questions'}
            </button>
          </div>
        </div>
      </div>

      {/* 10 Editable Brief Sections */}
      <div className="grid gap-4">
        {brief.sections.map((section, idx) => {
          const hasUnconfirmed = section.content
            .toLowerCase()
            .includes('to be confirmed')
          return (
            <div
              key={section.id}
              className="rounded-xl border border-sand bg-white/90 p-5 shadow-sm"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor={`brief-sec-${section.id}`}
                  className="text-sm font-semibold text-mutedNavy"
                >
                  {idx + 1}. {section.title}
                </label>
                {hasUnconfirmed && (
                  <span className="rounded-full border border-amber-200 bg-champagne/70 px-2.5 py-0.5 text-xs font-medium text-amber-900">
                    Contains &ldquo;To be confirmed&rdquo;
                  </span>
                )}
              </div>
              <textarea
                id={`brief-sec-${section.id}`}
                rows={4}
                value={section.content}
                onChange={(e) =>
                  handleSectionChange(section.id, e.target.value)
                }
                className="mt-2.5 w-full rounded-lg border border-sand bg-ivory p-3 text-sm leading-relaxed text-charcoal focus:border-amberMuted focus:outline-none focus:ring-2 focus:ring-champagne"
              />
            </div>
          )
        })}
      </div>

      {/* Editable Deliverables Checklist */}
      <div className="rounded-2xl border border-sand bg-white/90 p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="text-base font-semibold text-mutedNavy">
              Deliverables Checklist
            </h4>
            <p className="text-xs text-warmGrey">
              {completedCount} of {brief.checklist.length} items checked · Edit
              items or add your own tasks below.
            </p>
          </div>
        </div>

        <ul className="mt-4 space-y-2.5">
          {brief.checklist.map((item) => (
            <li
              key={item.id}
              className="flex flex-wrap items-center gap-3 rounded-xl border border-sand bg-ivory px-3.5 py-2.5"
            >
              <input
                type="checkbox"
                checked={item.completed}
                onChange={() => handleToggleChecklistItem(item.id)}
                aria-label={`Mark ${item.title} completed`}
                className="h-4 w-4 accent-mutedNavy"
              />

              <input
                type="text"
                value={item.title}
                onChange={(e) =>
                  handleEditChecklistTitle(item.id, e.target.value)
                }
                className={`min-w-[200px] flex-1 bg-transparent text-sm focus:outline-none ${
                  item.completed
                    ? 'text-warmGrey line-through'
                    : 'text-charcoal'
                }`}
              />

              <span className="rounded-full border border-sand bg-white px-2.5 py-0.5 text-xs text-warmGrey">
                {item.category}
              </span>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                  item.status_note === 'Confirmed'
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : 'border-amber-200 bg-champagne text-amber-900'
                }`}
              >
                {item.status_note}
              </span>

              <button
                type="button"
                onClick={() => handleDeleteChecklistItem(item.id)}
                className="text-xs text-warmGrey hover:text-rose-700"
                title="Remove checklist item"
              >
                Remove
              </button>
            </li>
          ))}
        </ul>

        <form onSubmit={handleAddChecklistItem} className="mt-4 flex gap-2">
          <input
            type="text"
            value={newChecklistTitle}
            onChange={(e) => setNewChecklistTitle(e.target.value)}
            placeholder="Add a custom deliverable or verification step..."
            className="flex-1 rounded-lg border border-sand bg-ivory px-3 py-2 text-sm text-charcoal focus:border-amberMuted focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-lg border border-sand bg-linen px-4 py-2 text-xs font-medium text-mutedNavy hover:bg-champagne/60"
          >
            Add Item
          </button>
        </form>
      </div>
    </section>
  )
}

