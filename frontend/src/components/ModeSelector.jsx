import React from 'react'

export const USER_MODES = [
  {
    id: 'freelancer',
    title: 'Freelancer',
    subtitle: 'Best for solo designers, developers, and consultants',
    priorities: [
      'Project scope and pages',
      'Features, deliverables & design references',
      'Content ownership, budget & payment terms',
      'Timeline, milestones, responsibilities & revisions',
    ],
  },
  {
    id: 'small_team',
    title: 'Small Development Team',
    subtitle: 'Best for multi-person engineering or student project teams',
    priorities: [
      'Functional & non-functional requirements',
      'User roles, permissions & preferred stack',
      'APIs, integrations, data & dependencies',
      'Testing, deployment, modules & acceptance criteria',
    ],
  },
]

/**
 * Step 1: Select Freelancer or Small Development Team working mode.
 */
export default function ModeSelector({ selectedMode, onSelectMode }) {
  return (
    <section className="space-y-4 mode-section">
      <div>
        <h3 className="text-base font-semibold text-mutedNavy">
          Choose your working mode
        </h3>
        <p className="text-sm text-warmGrey">
          Analysis, missing-decision priorities, and brief structure adapt to
          your selection.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {USER_MODES.map((mode) => {
          const isSelected = selectedMode === mode.id
          return (
            <button
              key={mode.id}
              type="button"
              onClick={() => onSelectMode(mode.id)}
              aria-pressed={isSelected}
              className={`mode-card rounded-xl border p-5 text-left transition-colors ${
                isSelected
                  ? 'border-amberMuted bg-champagne shadow-sm is-selected'
                  : 'border-sand bg-white/80 hover:bg-linen/60'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <span className="mode-icon" aria-hidden="true">{mode.id === 'freelancer' ? <svg viewBox="0 0 24 24" fill="none"><circle cx="12" cy="8" r="3.5" stroke="currentColor" strokeWidth="1.7"/><path d="M5 20c0-4 3-6 7-6s7 2 7 6" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"/></svg> : <svg viewBox="0 0 24 24" fill="none"><circle cx="9" cy="8" r="3" stroke="currentColor" strokeWidth="1.7"/><path d="M3 19c0-3.6 2.5-5.4 6-5.4s6 1.8 6 5.4M16 5.5a3 3 0 0 1 0 5.8M17 14c2.5.4 4 2 4 5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"/></svg>}</span>
                  <h4 className="text-base font-semibold text-mutedNavy">
                    {mode.title}
                  </h4>
                  <p className="mt-1 text-xs text-warmGrey">{mode.subtitle}</p>
                </div>
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                    isSelected
                      ? 'border-amberMuted bg-champagne text-charcoal'
                      : 'border-sand bg-ivory text-warmGrey'
                  }`}
                >
                  {isSelected ? '✓ Selected' : 'Select'}
                </span>
              </div>

              <ul className="mt-4 space-y-1.5 text-sm text-charcoal">
                {mode.priorities.map((item) => (
                  <li key={item} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amberMuted" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </button>
          )
        })}
      </div>
    </section>
  )
}

