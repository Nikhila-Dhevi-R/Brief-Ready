import React, { useEffect, useMemo, useRef, useState } from 'react'

const categories = ['Requirement Amendment', 'Approved Brief', 'Technical Decision', 'Development Progress', 'Discussion', 'General']

function listText(items) {
    return (items || []).map((item) => typeof item === 'string' ? item : item.requirement || item.title || item.requirement_text || '').filter(Boolean).join('\n')
}

export default function ProjectDocumentation({ project, onUpdate, onProgress, onInvite, onLoadVersions, onHandover, onDownloadHandoverPdf, onClose }) {
    const [tab, setTab] = useState('overview')
    const [document, setDocument] = useState(project.document || {})
    const [title, setTitle] = useState(project.title || '')
    const [reason, setReason] = useState('')
    const [category, setCategory] = useState('General')
    const [versions, setVersions] = useState([])
    const [compareA, setCompareA] = useState('')
    const [compareB, setCompareB] = useState('')
    const [progress, setProgress] = useState({ status: 'Not Started', title: '', notes: '', category: 'Task' })
    const [inviteEmail, setInviteEmail] = useState('')
    const [handover, setHandover] = useState('')
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState('')
    const syncedRef = useRef({ id: project.id, version: project.current_version })

    const role = project.current_user_role || 'owner'
    const isViewer = role === 'viewer'
    const isOwner = role === 'owner'

    useEffect(() => {
        if (syncedRef.current.id !== project.id || syncedRef.current.version !== project.current_version) {
            syncedRef.current = { id: project.id, version: project.current_version }
            setDocument(project.document || {})
            setTitle(project.title || '')
        }
    }, [project])

    const setLines = (key, value) => setDocument((current) => ({ ...current, [key]: value.split('\n').map((item) => item.trim()).filter(Boolean) }))

    const save = async () => {
        if (!reason.trim()) { setError('A change reason is required for an approved version.'); return }
        setBusy(true); setError('')
        try { await onUpdate({ title, document, reason: reason.trim(), category }); setReason('') }
        catch (err) { setError(err.message) } finally { setBusy(false) }
    }

    const loadVersions = async () => {
        try {
            const result = await onLoadVersions(project.id)
            setVersions(result.versions || [])
            if (result.versions?.length) { setCompareA(result.versions[0].id); setCompareB(result.versions[Math.min(1, result.versions.length - 1)].id) }
        } catch (err) { setError(err.message) }
    }

    const generateHandover = async () => {
        setBusy(true); setError('')
        try { const result = await onHandover(project.id); setHandover(result.markdown); setTab('handover') }
        catch (err) { setError(err.message) } finally { setBusy(false) }
    }

    const downloadMarkdown = () => {
        const blob = new Blob([handover], { type: 'text/markdown;charset=utf-8' })
        const url = URL.createObjectURL(blob)
        const link = window.document.createElement('a'); link.href = url; link.download = `${title || 'project'}-handover.md`; link.click(); URL.revokeObjectURL(url)
    }

    const downloadPdf = async () => {
        if (!handover || !onDownloadHandoverPdf) return
        setBusy(true); setError('')
        try {
            const { blob, filename } = await onDownloadHandoverPdf(project.id, handover)
            const url = URL.createObjectURL(blob)
            const link = window.document.createElement('a')
            link.href = url
            link.download = filename || 'BriefReady_Project_Handover.pdf'
            link.click()
            URL.revokeObjectURL(url)
        } catch (err) {
            setError(err.message)
        } finally {
            setBusy(false)
        }
    }

    const comparePair = useMemo(() => ({ a: versions.find((v) => v.id === compareA), b: versions.find((v) => v.id === compareB) }), [versions, compareA, compareB])

    const addProgress = async () => {
        setBusy(true); setError('')
        try { await onProgress(progress); setProgress({ status: 'Not Started', title: '', notes: '', category: 'Task' }) }
        catch (err) { setError(err.message) } finally { setBusy(false) }
    }

    const inviteMember = async () => {
        try { await onInvite({ email: inviteEmail, role: 'developer' }); setInviteEmail('') }
        catch (err) { setError(err.message) }
    }

    const approvedSections = document.approvedBrief?.sections || []
    const checklistItems = document.deliverablesChecklist || []
    const technicalDecisions = document.technicalDecisions || []

    return (
        <section className="document-panel mt-6">
            <div className="document-header">
                <div><span className="section-kicker">CENTRAL PROJECT WORKSPACE · ROLE: {role.toUpperCase()}</span><h2>{project.title}</h2><p>Shared PostgreSQL project knowledge, version history and development progress.</p></div>
                <div className="document-actions"><button type="button" className="header-button" onClick={onClose}>Close workspace</button><button type="button" className="header-button header-button-primary" onClick={generateHandover} disabled={busy}>Generate handover</button></div>
            </div>

            <div className="final-tabs mt-5">
                {[['overview', 'Overview'], ['requirements', 'Requirements'], ['progress', 'Progress & Decisions'], ['history', 'Version History'], ['handover', 'Handover']].map(([id, label]) => <button key={id} role="tab" aria-selected={tab === id} onClick={() => { setTab(id); if (id === 'history') loadVersions() }}>{label}</button>)}
            </div>

            {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
            {isViewer && <p className="mt-2 text-xs text-warmGrey">Read-only access: your assigned role is Viewer.</p>}

            {tab === 'overview' && <div className="mt-5 space-y-4">
                <label className="block text-sm font-medium">Project title<input className="mt-2 w-full rounded-xl border border-sand bg-ivory px-4 py-3" value={title} readOnly={isViewer} onChange={(e) => setTitle(e.target.value)} /></label>
                <label className="block text-sm font-medium">Project overview<textarea className="mt-2 min-h-28 w-full rounded-xl border border-sand bg-ivory px-4 py-3" value={document.projectOverview || ''} readOnly={isViewer} onChange={(e) => setDocument({ ...document, projectOverview: e.target.value })} /></label>
                <label className="block text-sm font-medium">Original client request<textarea className="mt-2 min-h-32 w-full rounded-xl border border-sand bg-ivory px-4 py-3" value={document.originalClientRequest || ''} readOnly /></label>
                <p className="text-xs text-warmGrey">The original client request is preserved separately from approved brief edits and team decisions.</p>
                {approvedSections.length > 0 && <div className="mt-4 rounded-xl border border-sand bg-ivory p-4"><h3 className="text-base font-semibold text-mutedNavy">Approved project brief</h3><div className="mt-3 space-y-3">{approvedSections.map((sec, idx) => <div key={sec.id || idx} className="rounded-lg bg-white p-3 border border-sand"><h4 className="text-sm font-semibold text-charcoal">{idx + 1}. {sec.title}</h4><p className="mt-1 whitespace-pre-wrap text-sm text-warmGrey">{sec.content}</p></div>)}</div></div>}
                {checklistItems.length > 0 && <div className="mt-4 rounded-xl border border-sand bg-ivory p-4"><h3 className="text-base font-semibold text-mutedNavy">Deliverables checklist</h3><ul className="mt-3 space-y-2">{checklistItems.map((item, idx) => <li key={item.id || idx} className="flex items-center gap-2 rounded-lg bg-white px-3 py-2 text-sm border border-sand"><input type="checkbox" checked={Boolean(item.completed)} disabled={isViewer} onChange={(e) => { const next = checklistItems.map((x, i) => (x.id && item.id ? x.id === item.id : i === idx) ? { ...x, completed: e.target.checked } : x); setDocument({ ...document, deliverablesChecklist: next }) }} /><span className="flex-1">{item.title}</span><span className="text-xs text-warmGrey">{item.status_note || item.category}</span></li>)}</ul></div>}
            </div>}

            {tab === 'requirements' && <div className="mt-5 grid gap-4 md:grid-cols-2">
                {[['confirmedRequirements', 'Confirmed requirements'], ['unclearRequirements', 'Unclear requirements'], ['missingInformation', 'Missing information'], ['clarificationResponses', 'Client clarification responses']].map(([key, label]) => <label key={key} className="block text-sm font-medium">{label}<textarea className="mt-2 min-h-32 w-full rounded-xl border border-sand bg-ivory px-4 py-3" value={listText(document[key])} readOnly={isViewer || (!isOwner && key === 'confirmedRequirements')} onChange={(e) => setLines(key, e.target.value)} /><span className="mt-1 block text-xs font-normal text-warmGrey">One item per line.</span></label>)}
            </div>}

            {tab === 'progress' && <div className="mt-5 space-y-5">
                {!isViewer && <>
                    <div className="grid gap-3 md:grid-cols-4">
                        <label className="text-sm font-medium">Status<select className="mt-2 w-full rounded-xl border border-sand bg-ivory px-3 py-3" value={progress.status} onChange={(e) => setProgress({ ...progress, status: e.target.value })}>{['Not Started', 'In Progress', 'Completed', 'Blocked'].map(v => <option key={v}>{v}</option>)}</select></label>
                        <label className="text-sm font-medium">Category<select className="mt-2 w-full rounded-xl border border-sand bg-ivory px-3 py-3" value={progress.category} onChange={(e) => setProgress({ ...progress, category: e.target.value })}>{['Task', 'Technical Decision', 'Implementation Note', 'Maintenance Note', 'Discussion'].map(v => <option key={v}>{v}</option>)}</select></label>
                        <label className="text-sm font-medium md:col-span-2">Title<input className="mt-2 w-full rounded-xl border border-sand bg-ivory px-3 py-3" value={progress.title} onChange={(e) => setProgress({ ...progress, title: e.target.value })} /></label>
                    </div>
                    <label className="block text-sm font-medium">Notes<textarea className="mt-2 min-h-24 w-full rounded-xl border border-sand bg-ivory px-4 py-3" value={progress.notes} onChange={(e) => setProgress({ ...progress, notes: e.target.value })} /></label>
                    <button type="button" className="header-button header-button-primary" disabled={!progress.title.trim() || busy} onClick={addProgress}>Add progress update</button>
                </>}

                <div className="mt-6"><h3 className="text-base font-semibold text-mutedNavy">Recorded updates</h3>{(document.developmentProgress || []).length === 0 ? <p className="mt-2 text-sm text-warmGrey">No development updates recorded.</p> : <div className="mt-3 space-y-2">{[...(document.developmentProgress || [])].reverse().map((item) => <article key={item.id} className="rounded-xl border border-sand p-3"><div className="flex flex-wrap justify-between gap-2 text-xs"><strong>{item.title}</strong><span>{item.status}</span></div><p className="mt-1 text-sm text-warmGrey">{item.notes}</p><p className="mt-2 text-xs text-warmGrey">{item.author} · {item.timestamp ? new Date(item.timestamp).toLocaleString() : ''}</p></article>)}</div>}</div>

                {technicalDecisions.length > 0 && <div className="mt-6"><h3 className="text-base font-semibold text-mutedNavy">Technical decisions</h3><div className="mt-3 space-y-2">{[...technicalDecisions].reverse().map((item, idx) => <article key={item.id || idx} className="rounded-xl border border-sand p-3"><strong className="text-xs">{item.title || (typeof item === 'string' ? item : '')}</strong>{item.notes && <p className="mt-1 text-sm text-warmGrey">{item.notes}</p>}</article>)}</div></div>}

                {isOwner && <div className="mt-5 flex gap-2"><input className="flex-1 rounded-xl border border-sand bg-ivory px-3 py-2 text-sm" placeholder="Team member email" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} /><button type="button" className="header-button" onClick={inviteMember}>Invite member</button></div>}
            </div>}

            {tab === 'history' && <div className="mt-5">
                {versions.length === 0 ? <p className="text-sm text-warmGrey">No version history yet.</p> : <><div className="grid gap-3 md:grid-cols-2"><label className="text-sm">Version A<select className="mt-2 w-full rounded-lg border border-sand p-2" value={compareA} onChange={(e) => setCompareA(e.target.value)}>{versions.map(v => <option key={v.id} value={v.id}>v{v.version_number} · {v.changed_by}</option>)}</select></label><label className="text-sm">Version B<select className="mt-2 w-full rounded-lg border border-sand p-2" value={compareB} onChange={(e) => setCompareB(e.target.value)}>{versions.map(v => <option key={v.id} value={v.id}>v{v.version_number} · {v.changed_by}</option>)}</select></label></div><div className="mt-4 grid gap-3 md:grid-cols-2">{[comparePair.a, comparePair.b].filter(Boolean).map(v => <article key={v.id} className="rounded-xl border border-sand p-4"><h4 className="font-semibold">Version {v.version_number}</h4><p className="mt-1 text-xs text-warmGrey">{v.changed_by} · {new Date(v.created_at).toLocaleString()}</p><p className="mt-2 text-sm"><strong>Category:</strong> {v.category}</p><p className="mt-1 text-sm"><strong>Reason:</strong> {v.reason}</p><details className="mt-3 text-xs"><summary>Previous content</summary><pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap">{v.previous_content}</pre></details><details className="mt-2 text-xs"><summary>Updated content</summary><pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap">{v.updated_content}</pre></details></article>)}</div></>}</div>}

            {tab === 'handover' && <div className="mt-5"><label className="block text-sm font-medium">Generated handover document<textarea className="mt-2 min-h-[420px] w-full rounded-xl border border-sand bg-ivory px-4 py-3 font-mono text-sm" value={handover} onChange={(e) => setHandover(e.target.value)} /></label><div className="mt-3 flex gap-2"><button type="button" className="header-button header-button-primary" disabled={!handover || busy} onClick={downloadMarkdown}>Export Markdown</button><button type="button" className="header-button" disabled={!handover || busy} onClick={downloadPdf}>Print / Save PDF</button></div></div>}

            {tab !== 'handover' && !isViewer && <div className="mt-6 rounded-xl border border-amber-200 bg-amber-50 p-4"><div className="grid gap-3 md:grid-cols-[1fr_220px]"><label className="text-sm font-medium">Reason for meaningful change<input className="mt-2 w-full rounded-lg border border-sand bg-white px-3 py-2" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Explain why this change is needed" /></label><label className="text-sm font-medium">Change category<select className="mt-2 w-full rounded-lg border border-sand bg-white px-3 py-2" value={category} onChange={(e) => setCategory(e.target.value)}>{categories.filter((c) => isOwner || (c !== 'Requirement Amendment' && c !== 'Approved Brief')).map(v => <option key={v}>{v}</option>)}</select></label></div><button type="button" className="header-button header-button-primary mt-3" disabled={busy || !reason.trim()} onClick={save}>{busy ? 'Saving…' : 'Save approved version'}</button></div>}
        </section>
    )
}
