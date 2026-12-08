import React from 'react'

/**
 * Local Storage Saved Drafts panel allowing users to return to or delete drafts.
 */
export default function SavedDraftsPanel({
  drafts,
  activeDraftId,
  onLoadDraft,
  onDeleteDraft,
  onClose,
}) {
  return (
    <section className="rounded-2xl border border-sand bg-white/95 p-6 shadow-sm">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-mutedNavy">
            Saved project drafts
          </h3>
          <p className="text-xs text-warmGrey">
            Saved in this browser profile, ready to pick up where you left off.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg border border-sand bg-ivory px-3 py-1 text-xs text-warmGrey hover:bg-linen"
        >
          Close
        </button>
      </div>

      {drafts.length === 0 ? (
        <p className="mt-4 rounded-xl border border-sand bg-ivory p-4 text-sm text-warmGrey">
          No saved drafts yet. Analyse a request or click &ldquo;Save Draft
          Locally&rdquo; in the Brief workspace to keep a project here.
        </p>
      ) : (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {drafts.map((draft) => {
            const isCurrent = draft.id === activeDraftId
            const title =
              draft.brief?.project_title ||
              (draft.clientRequest
                ? `${draft.clientRequest.slice(0, 52)}${
                    draft.clientRequest.length > 52 ? '...' : ''
                  }`
                : 'Untitled Draft')
            const updatedLabel = draft.updatedAt
              ? new Date(draft.updatedAt).toLocaleString()
              : ''

            return (
              <div
                key={draft.id}
                className={`flex flex-col justify-between rounded-xl border p-4 ${
                  isCurrent
                    ? 'border-amberMuted bg-champagne/35'
                    : 'border-sand bg-ivory'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded-full border border-sand bg-white px-2 py-0.5 text-[11px] font-medium text-mutedNavy">
                      {draft.mode === 'small_team'
                        ? 'Small Team'
                        : 'Freelancer'}
                    </span>
                    {updatedLabel && (
                      <span className="text-[11px] text-warmGrey">
                        {updatedLabel}
                      </span>
                    )}
                  </div>
                  <h4 className="mt-2 text-sm font-semibold text-mutedNavy">
                    {title}
                  </h4>
                  <p className="mt-1 text-xs text-warmGrey">{draft.brief ? 'Brief available' : draft.analysis ? 'Analysis available' : 'Request draft'}</p>
                  {draft.analysis?.completeness && (
                    <p className="mt-1 text-xs text-warmGrey">
                      {draft.analysis.completeness.confirmed_count} confirmed ·{' '}
                      {draft.analysis.completeness.unclear_count} unclear ·{' '}
                      {draft.analysis.completeness.missing_count} missing
                    </p>
                  )}
                </div>

                <div className="mt-3 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => onDeleteDraft(draft.id)}
                    className="rounded-lg px-2.5 py-1 text-xs text-warmGrey hover:text-rose-700"
                  >
                    Delete
                  </button>
                  <button
                    type="button"
                    onClick={() => onLoadDraft(draft)}
                    className="rounded-lg bg-mutedNavy px-3 py-1.5 text-xs font-medium text-ivory hover:bg-charcoal"
                  >
                    {isCurrent ? 'Loaded' : 'Open Draft'}
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}

