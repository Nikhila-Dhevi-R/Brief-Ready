import React from 'react'

export default function ModelSettings({ catalog, preferredModelId, requestModelId, onPreferredChange, onRequestChange, onCompare }) {
    const models = catalog?.models || []
    const providers = catalog?.providers || []

    if (!models.length) {
        return (
            <section className="mode-section rounded-xl border border-sand bg-white p-5">
                <h3 className="text-base font-semibold text-mutedNavy">AI Model Settings</h3>
                <p className="mt-2 text-sm text-warmGrey">No AI provider is currently configured. Set GEMINI_API_KEY or OPENAI_API_KEY on the backend.</p>
            </section>
        )
    }

    return (
        <section className="mode-section rounded-xl border border-sand bg-white p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                    <h3 className="text-base font-semibold text-mutedNavy">AI Model Settings</h3>
                    <p className="mt-1 text-sm text-warmGrey">Choose the provider and model used for this workflow.</p>
                </div>
                <button type="button" className="header-button" onClick={onCompare} disabled={models.length < 2}>Compare models</button>
            </div>

            <div className="mt-4 grid gap-4 md:grid-cols-2">
                <label className="block text-sm font-medium">
                    Saved preference
                    <select className="mt-2 w-full rounded-xl border border-sand bg-ivory px-4 py-3" value={preferredModelId || ''} onChange={(event) => onPreferredChange(event.target.value)}>
                        {models.map((model) => <option key={model.id} value={model.id}>{model.display_name} · {model.tier}</option>)}
                    </select>
                </label>
                <label className="block text-sm font-medium">
                    Per-request override
                    <select className="mt-2 w-full rounded-xl border border-sand bg-ivory px-4 py-3" value={requestModelId || ''} onChange={(event) => onRequestChange(event.target.value)}>
                        <option value="">Use saved preference</option>
                        {models.map((model) => <option key={model.id} value={model.id}>{model.display_name}</option>)}
                    </select>
                </label>
            </div>

            <div className="mt-4 flex flex-wrap gap-2 text-xs text-warmGrey">
                {providers.filter((provider) => provider.configured).map((provider) => (
                    <span key={provider.id} className="rounded-full bg-emerald-50 px-3 py-1 text-green-800">{provider.name} · {provider.available_model_count} configured</span>
                ))}
            </div>

            <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {models.map((model) => (
                    <article key={model.id} className={`rounded-xl border p-4 ${(requestModelId || preferredModelId) === model.id ? 'border-green-700 bg-emerald-50/40' : 'border-sand bg-ivory'}`}>
                        <div className="flex items-start justify-between gap-2">
                            <div>
                                <p className="text-xs font-bold uppercase tracking-wide text-green-800">{model.provider_name}</p>
                                <h4 className="mt-1 font-semibold text-mutedNavy">{model.display_name}</h4>
                            </div>
                            <span className="rounded-full border border-sand bg-white px-2 py-1 text-xs font-semibold text-charcoal">{model.tier}</span>
                        </div>
                        <p className="mt-2 text-xs leading-5 text-warmGrey">{model.description}</p>
                        <p className="mt-2 text-xs leading-5 text-charcoal">{model.capability_summary}</p>
                        <div className="mt-3 flex justify-between gap-2 border-t border-sand pt-3 text-xs text-warmGrey">
                            <span>Speed: {model.speed_tier}</span>
                            <span>{model.pricing.available ? `Input $${model.pricing.input_per_1m_usd}/1M · Output $${model.pricing.output_per_1m_usd}/1M` : 'Pricing unavailable'}</span>
                        </div>
                    </article>
                ))}
            </div>
        </section>
    )
}
