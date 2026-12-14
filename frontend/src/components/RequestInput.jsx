import React, { useState } from 'react'

export const MAX_REQUEST_CHARS = 5000

const SAMPLE_REQUEST =
  'Hi! We need a modern shopping website with payment integration and customer accounts. It should feel simple and user-friendly on mobile too. Please share how fast you can launch it—we are hoping to go live ASAP.'

/**
 * Step 2: Client request textarea with character counter, validation, and Analyze trigger.
 */
export default function RequestInput({
  clientRequest,
  onChangeRequest,
  onAnalyze,
  isAnalyzing,
  errorMessage,
  remainingDailyAnalyses,
  dailyLimit,
  geminiConfigured,
}) {
  const [validationError, setValidationError] = useState('')

  const charCount = clientRequest.length
  const isOverLimit = charCount > MAX_REQUEST_CHARS
  const limitReached = remainingDailyAnalyses <= 0

  const handleTextChange = (event) => {
    const nextValue = event.target.value
    if (nextValue.length <= MAX_REQUEST_CHARS) {
      onChangeRequest(nextValue)
      if (validationError && nextValue.trim()) {
        setValidationError('')
      }
    }
  }

  const handleSubmit = (event) => {
    event.preventDefault()
    if (!clientRequest.trim()) {
      setValidationError(
        'Please paste a client project request before starting analysis.'
      )
      return
    }
    if (isOverLimit) {
      setValidationError('Request exceeds the 5,000 character limit.')
      return
    }
    setValidationError('')
    onAnalyze()
  }

  return (
    <section className="rounded-2xl border border-sand bg-white/85 p-6 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-mutedNavy">
            Paste the client project request
          </h3>
          <p className="mt-1 text-sm text-warmGrey">
            Paste an email, chat message, or project note. BriefReady preserves
            your exact original text.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            onChangeRequest(SAMPLE_REQUEST)
            setValidationError('')
          }}
          className="rounded-lg border border-sand bg-linen px-3 py-1.5 text-xs font-medium text-mutedNavy transition-colors hover:bg-champagne/60"
        >
          Load Example Request
        </button>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 space-y-3">
        {isAnalyzing && <div className="clarity-engine" role="status" aria-live="polite"><div><strong>Clarity Engine is analysing your request</strong><p>Looking for stated requirements and decisions that need your input. This may take a moment.</p></div><span className="clarity-engine-loader" aria-hidden="true" /></div>}
        <div>
          <label htmlFor="client-request-input" className="sr-only">
            Client project request
          </label>
          <textarea
            id="client-request-input"
            rows={6}
            value={clientRequest}
            onChange={handleTextChange}
            placeholder="Example: Build a modern shopping website with payment integration..."
            className="w-full rounded-xl border border-sand bg-ivory p-4 text-sm leading-relaxed text-charcoal placeholder:text-warmGrey/70 focus:border-amberMuted focus:outline-none focus:ring-2 focus:ring-champagne"
          />
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="text-warmGrey">
              Daily MVP quota: {dailyLimit - remainingDailyAnalyses} /{' '}
              {dailyLimit} analyses used today
            </span>
            <span
              className={
                charCount > MAX_REQUEST_CHARS * 0.9
                  ? 'font-medium text-amberMuted'
                  : 'text-warmGrey'
              }
            >
              {charCount.toLocaleString()} /{' '}
              {MAX_REQUEST_CHARS.toLocaleString()} characters
            </span>
          </div>
        </div>

        {geminiConfigured === false && (
          <div className="rounded-lg border border-amber-200 bg-champagne/50 px-4 py-3 text-xs text-charcoal">
            <strong>Setup note:</strong> The backend is running, but{' '}
            <code>GEMINI_API_KEY</code> is not configured in{' '}
            <code>backend/.env</code> yet. Copy{' '}
            <code>backend/.env.example</code> to <code>backend/.env</code> and
            add your Gemini API key to run live AI analysis.
          </div>
        )}

        {(validationError || errorMessage) && (
          <div
            role="alert"
            className="rounded-lg border border-sand bg-blush/60 px-4 py-3 text-sm text-charcoal"
          >
            {validationError || errorMessage}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <p className="text-xs text-warmGrey">
            Avoid pasting sensitive passwords, API keys, or confidential client
            credentials.
          </p>

          <button
            type="submit"
            disabled={isAnalyzing || limitReached}
            className="rounded-lg bg-mutedNavy px-5 py-2.5 text-sm font-medium text-ivory transition-colors hover:bg-charcoal disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isAnalyzing
              ? 'Analysing Request...'
              : limitReached
                ? 'Daily Limit Reached (5/5)'
                : 'Analyse Request'}
          </button>
        </div>
      </form>
    </section>
  )
}
