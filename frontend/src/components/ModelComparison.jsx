import React, { useState } from 'react'

export default function ModelComparison({ catalog, clientRequest, mode, onCompare, onClose }) {
    const [selectedIds, setSelectedIds] = useState((catalog?.models || []).slice(0, 2).map((model) => model.id))
    const [result, setResult] = useState(null)
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState('')
    const models = catalog?.models || []

    const toggle = (id) => setSelectedIds((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id])

    const run = async () => {
        if (selectedIds.length < 2) return
        setLoading(true); setError(''); setResult(null)
        try {
            setResult(await onCompare({ clientRequest, mode, modelIds: selectedIds }))
        } catch (err) {
            setError(err.message || 'Unable to compare models.')
        } finally {
            setLoading(false)
        }
    }

    return (
        <section className="mode-section rounded-xl border border-sand bg-white p-5">
            <div className="flex items-start justify-between gap-3">
                <div><h3 className="text-base font-semibold text-mutedNavy">Compare AI models</h3><p className="mt-1 text-sm text-warmGrey">The same source request and validation pipeline are used for every model.</p></div>
                <button type="button" className="header-button" onClick={onClose}>Close</button>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
                {models.map((model) => (
                    <label key={model.id} className={`cursor-pointer rounded-lg border px-3 py-2 text-sm ${selectedIds.includes(model.id) ? 'border-green-700 bg-emerald-50 text-green-900' : 'border-sand bg-ivory text-charcoal'}`}>
                        <input type="checkbox" className="mr-2" checked={selectedIds.includes(model.id)} onChange={() => toggle(model.id)} />
                        {model.display_name}
                    </label>
                ))}
            </div>

            <button type="button" className="header-button header-button-primary mt-4" disabled={loading || selectedIds.length < 2} onClick={run}>{loading ? 'Comparing…' : 'Run comparison'}</button>
            {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}

            {result && (
                <div className="mt-5 space-y-4">
                    <div className="rounded-xl bg-emerald-50 p-3 text-sm text-green-900">
                        {result.summary.succeeded_count} model(s) succeeded · {result.summary.failed_count} failed
                        {result.summary.fastest_model_id && <> · Fastest: {result.results.find((item) => item.model_id === result.summary.fastest_model_id)?.display_name}</>}
                    </div>
                    <div className="grid gap-4 lg:grid-cols-2">
                        {result.results.map((entry) => (
                            <article key={entry.model_id} className="rounded-xl border border-sand p-4">
                                <div className="flex items-start justify-between gap-2"><div><p className="text-xs font-bold text-green-800">{entry.provider_name}</p><h4 className="font-semibold text-mutedNavy">{entry.display_name}</h4></div><span className="text-xs">{entry.status}</span></div>
                                {entry.status === 'error' ? <p className="mt-3 text-sm text-red-700">{entry.error}</p> : (
                                    <>
                                        <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-charcoal">
                                            <div className="rounded-lg bg-ivory p-2"><dt className="text-warmGrey">Measured response time</dt><dd className="mt-1 font-semibold">{entry.metrics.total_latency_ms != null ? `${entry.metrics.total_latency_ms} ms` : 'Unavailable'}</dd></div>
                                            <div className="rounded-lg bg-ivory p-2"><dt className="text-warmGrey">Provider-reported tokens</dt><dd className="mt-1 font-semibold">{entry.metrics.usage_available ? entry.metrics.total_tokens ?? 'Unavailable' : 'Unavailable'}</dd></div>
                                            <div className="rounded-lg bg-ivory p-2"><dt className="text-warmGrey">Estimated cost</dt><dd className="mt-1 font-semibold">{entry.metrics.cost_available ? `$${entry.metrics.estimated_cost_usd.toFixed(6)} USD` : 'Unavailable'}</dd></div>
                                            <div className="rounded-lg bg-ivory p-2"><dt className="text-warmGrey">Validation score</dt><dd className="mt-1 font-semibold">{entry.validation_outcome?.score_percent ?? 0}%</dd></div>
                                        </dl>
                                        <p className="mt-3 text-xs text-warmGrey">Confirmed: {entry.validation_outcome?.confirmed_count} · Unclear: {entry.validation_outcome?.unclear_count} · Missing: {entry.validation_outcome?.missing_count}</p>
                                        <p className="mt-1 text-xs text-warmGrey">Clarifications: {entry.clarifications?.status === 'success' ? entry.clarifications.question_count : entry.clarifications?.status === 'error' ? entry.clarifications.error : 'Not requested'}</p>
                                    </>
                                )}
                            </article>
                        ))}
                    </div>
                    {!!result.summary.classification_differences.length && (
                        <details className="rounded-xl border border-sand p-4">
                            <summary className="cursor-pointer font-semibold text-mutedNavy">Classification differences</summary>
                            <div className="mt-3 space-y-2">
                                {result.summary.classification_differences.filter((item) => item.differs).map((item) => (
                                    <div key={item.topic} className="text-sm"><strong>{item.topic}</strong>{Object.entries(item.statuses_by_model).map(([id, status]) => <span key={id} className="ml-2 rounded bg-ivory px-2 py-1 text-xs">{result.results.find((r) => r.model_id === id)?.display_name}: {status}</span>)}</div>
                                ))}
                            </div>
                        </details>
                    )}
                </div>
            )}
        </section>
    )
}
