import React, { useMemo, useState } from 'react'
import EvidenceExplorer from './EvidenceExplorer.jsx'

const STATUS_TABS = ['All', 'Confirmed', 'Unclear', 'Missing']

const STATUS_BADGE_STYLES = {
  Confirmed: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  Unclear: 'border-amber-200 bg-amber-50 text-amber-900',
  Missing: 'border-rose-200 bg-blush/70 text-rose-900',
}

function HighlightedRequest({ text, terms }) {
  const clean = (terms || []).filter(term => typeof term === 'string' && term.trim()).sort((a,b) => b.length-a.length)
  if (!clean.length) return text
  const pattern = new RegExp(`(${clean.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi')
  return text.split(pattern).map((part, index) => clean.some(term => term.toLowerCase() === part.toLowerCase()) ? <mark className="vague-highlight" key={index}>{part}</mark> : part)
}

const SOURCE_TYPE_LABELS = {
  original_request: 'Original Request',
  user_clarification: 'User Clarification',
  ai_suggestion: 'AI Suggestion',
}

/**
 * Step 4: Requirement Analysis Dashboard showing status-filtered requirements,
 * verbatim supporting evidence, vague term flags, and completeness guidance.
 */
export default function AnalysisDashboard({
  analysis,
  onStartClarification,
  onProceedToBrief,
}) {
  const [activeTab, setActiveTab] = useState('All')

  const {
    original_request: originalRequest,
    requirements,
    vague_terms_detected: vagueTermsDetected,
    completeness,
    warnings,
  } = analysis

  const filteredRequirements = useMemo(() => {
    if (activeTab === 'All') return requirements
    return requirements.filter((item) => item.status === activeTab)
  }, [requirements, activeTab])

  const counts = {
    All: requirements.length,
    Confirmed: completeness.confirmed_count,
    Unclear: completeness.unclear_count,
    Missing: completeness.missing_count,
  }

  const unresolvedCount =
    completeness.unclear_count + completeness.missing_count

  return (
    <section className="space-y-6">
      {/* Completeness Indicator + Trust Guidance */}
      <div className="analysis-summary"><div className="summary-ring" role="img" aria-label={`${completeness.score_percent}% of identified requirements confirmed`} style={{'--score':`${completeness.score_percent}%`}}><span>{completeness.score_percent}%</span></div><div className="summary-body"><span className="section-kicker">REQUIREMENT ANALYSIS</span><h2>Clarity at a glance</h2><p>{completeness.guidance_note}</p><div className="summary-segments" aria-label="Requirement classifications">{[['confirmed_count','#047857'],['unclear_count','#d97706'],['missing_count','#dc2626']].map(([key,color]) => <span key={key} style={{width:`${completeness.total_count ? completeness[key] / completeness.total_count * 100 : 0}%`,background:color}} />)}</div><div className="summary-counts"><span><i className="confirmed-dot" /> {completeness.confirmed_count} Confirmed</span><span><i className="unclear-dot" /> {completeness.unclear_count} Unclear</span><span><i className="missing-dot" /> {completeness.missing_count} Missing</span></div></div></div>

      <EvidenceExplorer analysis={analysis} onClarify={onStartClarification} />

      {/* Preserved Original Request + Vague Terms */}
      <div className="rounded-2xl border border-sand bg-linen/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-sm font-semibold text-mutedNavy">
            Original Client Request (Preserved Verbatim)
          </h4>
          {vagueTermsDetected && vagueTermsDetected.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-xs text-warmGrey">Vague terms:</span>
              {vagueTermsDetected.map((term) => (
                <span
                  key={term}
                  className="rounded-full border border-amber-200 bg-champagne px-2 py-0.5 text-xs font-medium text-amber-900"
                >
                  &ldquo;{term}&rdquo;
                </span>
              ))}
            </div>
          )}
        </div>
        <p className="mt-2 whitespace-pre-wrap rounded-xl border border-sand bg-ivory p-4 text-sm leading-relaxed text-charcoal">
          <HighlightedRequest text={originalRequest} terms={vagueTermsDetected} />
        </p>
      </div>

      {/* Evidence Validator Warnings (if any AI claim was downgraded) */}
      {warnings && warnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-champagne/50 p-4 text-xs text-charcoal">
          <p className="font-semibold text-mutedNavy">
            Evidence Guardrail Notes
          </p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4">
            {warnings.map((warning, idx) => (
              <li key={idx}>{warning}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Filter Tabs & Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2" role="tablist">
          {STATUS_TABS.map((tab) => {
            const active = activeTab === tab
            return (
              <button
                key={tab}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTab(tab)}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? 'border-mutedNavy bg-mutedNavy text-ivory'
                    : 'border-sand bg-white text-charcoal hover:bg-linen'
                }`}
              >
                {tab} ({counts[tab]})
              </button>
            )
          })}
        </div>

        <div className="flex flex-wrap gap-2">
          {onStartClarification && unresolvedCount > 0 && (
            <button
              type="button"
              onClick={onStartClarification}
              className="rounded-xl bg-emerald-800 px-6 py-4 text-base font-bold text-white shadow-lg ring-4 ring-emerald-100 transition hover:bg-emerald-900 focus:ring-emerald-300"
            >
              Clarify {unresolvedCount} Unresolved Items →
            </button>
          )}
          {onProceedToBrief && (
            <button
              type="button"
              onClick={onProceedToBrief}
              className="rounded-xl bg-mutedNavy px-6 py-4 text-base font-bold text-ivory transition-colors hover:bg-charcoal"
            >
              Go to Brief →
            </button>
          )}
        </div>
      </div>

      {/* Requirement Cards */}
      <div className="space-y-3">
        {filteredRequirements.length === 0 ? (
          <div className="rounded-xl border border-sand bg-white/70 p-6 text-center text-sm text-warmGrey">
            No requirements in the <strong>{activeTab}</strong> category.
          </div>
        ) : (
          filteredRequirements.map((item) => (
            <article
              key={item.id}
              className={`requirement-card requirement-${item.status.toLowerCase()} rounded-xl border border-sand bg-white/90 p-5 shadow-sm`}
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                        STATUS_BADGE_STYLES[item.status] ||
                        'border-sand bg-linen text-charcoal'
                      }`}
                    >
                      {item.status}
                    </span>
                    <span className="rounded-full border border-sand bg-ivory px-2.5 py-0.5 text-xs text-warmGrey">
                      {item.category}
                    </span>
                    <span className="rounded-full border border-sand bg-linen/70 px-2.5 py-0.5 text-xs text-mutedNavy">
                      {SOURCE_TYPE_LABELS[item.source_type] || item.source_type}
                    </span>
                    {item.status !== 'Confirmed' && (
                      <span className="rounded-full border border-sand bg-ivory px-2.5 py-0.5 text-xs font-medium text-warmGrey">
                        To be confirmed
                      </span>
                    )}
                  </div>
                  <h4 className="pt-1 text-base font-semibold text-mutedNavy">
                    {item.requirement}
                  </h4>
                </div>

                <span className="text-xs uppercase tracking-wide text-warmGrey">
                  {item.priority} priority
                </span>
              </div>

              {/* Supporting Source Phrase (only shown when verified; never on Missing) */}
              {item.source_quote && (
                <div className="mt-3 rounded-lg border border-sand bg-ivory px-3.5 py-2.5 text-xs">
                  <span className="font-medium text-warmGrey">
                    Source quote:{' '}
                  </span>
                  <span className="italic text-charcoal">
                    &ldquo;{item.source_quote}&rdquo;
                  </span>
                </div>
              )}

              {/* User Clarification Answer (kept distinct from original source quote) */}
              {item.user_answer && (
                <div className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5 text-xs text-emerald-950">
                  <span className="font-semibold">User clarification: </span>
                  <span>{item.user_answer}</span>
                </div>
              )}

              {/* Ambiguity / Missing Decision Explanation */}
              {item.ambiguity_reason && item.status !== 'Confirmed' && (
                <p className="mt-3 text-sm text-warmGrey">
                  <span className="font-medium text-charcoal">
                    Why this matters:{' '}
                  </span>
                  {item.ambiguity_reason}
                </p>
              )}

              {/* Vague terms on this specific item */}
              {item.vague_terms && item.vague_terms.length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
                  <span className="text-warmGrey">Ambiguous wording:</span>
                  {item.vague_terms.map((term) => (
                    <span
                      key={term}
                      className="rounded border border-amber-200 bg-champagne/60 px-2 py-0.5 text-amber-900"
                    >
                      {term}
                    </span>
                  ))}
                </div>
              )}
            </article>
          ))
        )}
      </div>
    </section>
  )
}
