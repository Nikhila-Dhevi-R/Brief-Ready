import React, { useCallback, useEffect, useState } from 'react'
import {
    listWorkspaces, createWorkspace, inviteWorkspaceMember, listWorkspaceInvitations,
    revokeWorkspaceInvitation, joinTeamByCode, listWorkspaceMembers,
    updateWorkspaceMemberRole, removeWorkspaceMember, addProjectToWorkspace,
    listProjectDiscussions, createProjectDiscussion, addDiscussionMessage,
    resolveDiscussion, convertDiscussion, listProjectChanges, decideProjectChange,
    listProjectTasks, createProjectTask, updateProjectTask, listNotifications,
    markNotificationRead,
} from '../services/api.js'

export default function TeamCollaboration({ project, onClose, onJoined, onProjectChanged }) {
    const [workspaces, setWorkspaces] = useState([])
    const [workspaceName, setWorkspaceName] = useState('')
    const [activeWorkspace, setActiveWorkspace] = useState(null)
    const [members, setMembers] = useState([])
    const [invitations, setInvitations] = useState([])
    const [inviteEmail, setInviteEmail] = useState('')
    const [inviteRole, setInviteRole] = useState('developer')
    const [invitation, setInvitation] = useState(null)
    const [copiedCode, setCopiedCode] = useState('')
    const [acceptCode, setAcceptCode] = useState('')
    const [notice, setNotice] = useState('')
    const [discussions, setDiscussions] = useState([])
    const [discussionTitle, setDiscussionTitle] = useState('')
    const [discussionBody, setDiscussionBody] = useState('')
    const [requirementId, setRequirementId] = useState('')
    const [messageDraft, setMessageDraft] = useState({})
    const [changes, setChanges] = useState([])
    const [tasks, setTasks] = useState([])
    const [task, setTask] = useState({ title: '', description: '', priority: 'medium', assignee_id: '', due_at: '' })
    const [notifications, setNotifications] = useState([])
    const [error, setError] = useState('')
    const [busy, setBusy] = useState(false)

    const loadWorkspaceDetails = useCallback(async (ws) => {
        if (!ws) {
            setMembers([])
            setInvitations([])
            return
        }
        try {
            const memberRes = await listWorkspaceMembers(ws.id)
            setMembers(memberRes.members || [])
            if (ws.role === 'owner') {
                const invRes = await listWorkspaceInvitations(ws.id)
                setInvitations(invRes.invitations || [])
            } else {
                setInvitations([])
            }
        } catch (e) {
            setError(e.message)
        }
    }, [])

    const refresh = useCallback(async (preferredWorkspaceId = null) => {
        try {
            const [w, d, c, t, n] = await Promise.all([
                listWorkspaces(),
                listProjectDiscussions(project.id),
                listProjectChanges(project.id),
                listProjectTasks(project.id),
                listNotifications(),
            ])
            const wsList = w.workspaces || []
            setWorkspaces(wsList)
            setDiscussions(d.discussions || [])
            setChanges(c.changes || [])
            setTasks(t.tasks || [])
            setNotifications(n.notifications || [])

            const targetId = preferredWorkspaceId || activeWorkspace?.id
            const selected =
                wsList.find((item) => item.id === targetId) ||
                wsList.find((item) => (item.project_ids || []).includes(project.id)) ||
                wsList[0] ||
                null
            if (selected) {
                setActiveWorkspace(selected)
                await loadWorkspaceDetails(selected)
            } else {
                setActiveWorkspace(null)
                setMembers([])
                setInvitations([])
            }
        } catch (e) {
            setError(e.message)
        }
    }, [project.id, activeWorkspace?.id, loadWorkspaceDetails])

    useEffect(() => {
        refresh()
        const timer = setInterval(() => {
            refresh()
            if (onProjectChanged) onProjectChanged()
        }, 15000)
        return () => clearInterval(timer)
    }, [project.id])

    const openWorkspace = async (ws) => {
        setActiveWorkspace(ws)
        setError('')
        await loadWorkspaceDetails(ws)
    }

    const createWs = async () => {
        if (!workspaceName.trim()) return
        setBusy(true); setError(''); setNotice('')
        try {
            const ws = await createWorkspace({ name: workspaceName.trim() })
            await addProjectToWorkspace(ws.id, project.id)
            setWorkspaceName('')
            setNotice(`Workspace "${ws.name}" created and linked to this project.`)
            await refresh(ws.id)
            if (onProjectChanged) onProjectChanged()
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const linkCurrentProject = async () => {
        if (!activeWorkspace) return
        setBusy(true); setError(''); setNotice('')
        try {
            await addProjectToWorkspace(activeWorkspace.id, project.id)
            setNotice(`Project linked to "${activeWorkspace.name}".`)
            await refresh(activeWorkspace.id)
            if (onProjectChanged) onProjectChanged()
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const invite = async () => {
        if (!activeWorkspace) return
        setBusy(true); setError(''); setNotice('')
        try {
            const payload = { role: inviteRole }
            if (inviteEmail.trim()) payload.email = inviteEmail.trim()
            const r = await inviteWorkspaceMember(activeWorkspace.id, payload)
            setInvitation(r)
            setInviteEmail('')
            setNotice(r.is_team_code ? 'Team invitation code generated.' : `Invitation sent for ${r.email}.`)
            await loadWorkspaceDetails(activeWorkspace)
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const copyCode = async (code) => {
        try {
            await navigator.clipboard.writeText(code)
            setCopiedCode(code)
            setTimeout(() => setCopiedCode(''), 2000)
        } catch {
            setError('Unable to copy code. Please copy it manually.')
        }
    }

    const revokeCode = async (invitationId) => {
        if (!activeWorkspace) return
        setBusy(true); setError(''); setNotice('')
        try {
            await revokeWorkspaceInvitation(activeWorkspace.id, invitationId)
            if (invitation?.invitation_id === invitationId) setInvitation(null)
            setNotice('Invitation code revoked.')
            await loadWorkspaceDetails(activeWorkspace)
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const changeRole = async (memberUserId, newRole) => {
        if (!activeWorkspace) return
        setBusy(true); setError(''); setNotice('')
        try {
            await updateWorkspaceMemberRole(activeWorkspace.id, memberUserId, newRole)
            setNotice('Member role updated.')
            await refresh(activeWorkspace.id)
            if (onProjectChanged) onProjectChanged()
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const removeMember = async (memberUserId) => {
        if (!activeWorkspace) return
        setBusy(true); setError(''); setNotice('')
        try {
            await removeWorkspaceMember(activeWorkspace.id, memberUserId)
            setNotice('Member removed from workspace.')
            await loadWorkspaceDetails(activeWorkspace)
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const accept = async () => {
        if (!acceptCode.trim()) return
        setBusy(true); setError(''); setNotice('')
        try {
            const res = await joinTeamByCode(acceptCode.trim())
            setAcceptCode('')
            setNotice(`Joined workspace "${res.workspace_name}" as ${res.role}.`)
            await refresh(res.workspace_id)
            if (onJoined) await onJoined(res)
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const postDiscussion = async () => {
        if (!discussionTitle.trim() || !discussionBody.trim()) return
        setBusy(true); setError('')
        try {
            await createProjectDiscussion(project.id, { title: discussionTitle.trim(), requirement_id: requirementId.trim() || null, body: discussionBody.trim() })
            setDiscussionTitle(''); setDiscussionBody(''); setRequirementId('')
            await refresh()
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const postReply = async (id) => {
        const body = messageDraft[id]?.trim()
        if (!body) return
        setBusy(true); setError('')
        try {
            await addDiscussionMessage(id, { body })
            setMessageDraft({ ...messageDraft, [id]: '' })
            await refresh()
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const convert = (id, kind) => convertDiscussion(id, {
        kind,
        reason: 'Converted from team discussion',
        proposed_content: window.prompt('Enter the proposed content or action:') || '',
        requirement_id: null,
    }).then(() => refresh()).catch(e => setError(e.message))

    const decideChange = async (changeId, decision) => {
        setBusy(true); setError('')
        try {
            await decideProjectChange(changeId, decision)
            await refresh()
            if (onProjectChanged) await onProjectChanged()
        } catch (e) { setError(e.message) } finally { setBusy(false) }
    }

    const projectRole = project.current_user_role || activeWorkspace?.role || 'owner'
    const isViewer = projectRole === 'viewer'
    const isWorkspaceOwner = activeWorkspace?.role === 'owner'
    const isLinkedToProject = activeWorkspace && (activeWorkspace.project_ids || []).includes(project.id)

    return <section className="document-panel mt-6">
        <div className="document-header"><div><span className="section-kicker">TEAM COLLABORATION</span><h2>{project.title}</h2><p>Discussions, decisions, task allocation and notifications for authorised team members.</p></div><button type="button" className="header-button" onClick={onClose}>Close collaboration</button></div>
        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
        {notice && <p role="status" className="mt-3 text-sm font-medium text-emerald-800">{notice}</p>}

        <div className="mt-5 grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)_280px]">
            <aside className="rounded-xl border border-sand p-4"><h3 className="font-semibold text-mutedNavy">Team workspaces</h3>
                <div className="mt-3 flex gap-2"><input className="min-w-0 flex-1 rounded-lg border border-sand px-2 py-2 text-sm" placeholder="New workspace" value={workspaceName} onChange={e => setWorkspaceName(e.target.value)} /><button type="button" className="header-button" disabled={busy} onClick={createWs}>Create</button></div>
                <div className="mt-3 space-y-2">{workspaces.map(ws => <button type="button" key={ws.id} className={`w-full rounded-lg border px-3 py-2 text-left text-sm ${activeWorkspace?.id === ws.id ? 'border-green-700 bg-emerald-50' : 'border-sand'}`} onClick={() => openWorkspace(ws)}><strong>{ws.name}</strong><span className="block text-xs text-warmGrey">{ws.role}</span></button>)}</div>

                {activeWorkspace && !isLinkedToProject && !isViewer && (
                    <button type="button" className="header-button mt-3 w-full" disabled={busy} onClick={linkCurrentProject}>Link current project to workspace</button>
                )}

                {activeWorkspace && <div className="mt-4 border-t border-sand pt-3"><h4 className="text-sm font-semibold">Members</h4><div className="mt-2 space-y-2">{members.map(member => <div key={member.id} className="rounded-lg border border-sand bg-ivory p-2 text-xs"><div className="flex items-center justify-between gap-2"><strong>{member.name}</strong><span className="capitalize text-warmGrey">{member.role}</span></div>{isWorkspaceOwner && <div className="mt-2 flex items-center gap-1"><select aria-label={`Role for ${member.name}`} className="min-w-0 flex-1 rounded border border-sand bg-white px-1.5 py-1 text-xs" value={member.role} disabled={busy} onChange={e => changeRole(member.id, e.target.value)}><option value="owner">Owner</option><option value="admin">Admin</option><option value="developer">Developer</option><option value="viewer">Viewer</option></select>{member.role !== 'owner' && <button type="button" className="rounded border border-sand bg-white px-2 py-1 text-xs text-red-700" disabled={busy} onClick={() => removeMember(member.id)}>Remove</button>}</div>}</div>)}</div></div>}

                {isWorkspaceOwner && <div className="mt-4 space-y-2 border-t border-sand pt-3"><h4 className="text-sm font-semibold">Team invitation code</h4><input className="w-full rounded-lg border border-sand px-2 py-2 text-sm" placeholder="Email (optional for team code)" value={inviteEmail} onChange={e => setInviteEmail(e.target.value)} /><select className="w-full rounded-lg border border-sand px-2 py-2 text-sm" value={inviteRole} onChange={e => setInviteRole(e.target.value)}><option value="admin">Admin</option><option value="developer">Developer</option><option value="viewer">Viewer</option></select><button type="button" className="header-button w-full" disabled={busy} onClick={invite}>Generate team code</button>
                    {invitation && <div className="rounded-lg bg-amber-50 p-2 text-xs"><p>Share this team code:</p><div className="mt-1 flex items-center gap-2"><strong className="min-w-0 flex-1 break-all">{invitation.code}</strong><button type="button" className="header-button" onClick={() => copyCode(invitation.code)}>{copiedCode === invitation.code ? 'Copied' : 'Copy'}</button></div><p className="mt-1">Role: {invitation.role} · Expires {new Date(invitation.expires_at).toLocaleDateString()}</p></div>}
                    {invitations.filter(item => item.status === 'active').length > 0 && <div className="space-y-1.5 pt-2"><p className="text-xs font-semibold text-warmGrey">Active codes</p>{invitations.filter(item => item.status === 'active').map(item => <div key={item.id} className="rounded-lg border border-sand bg-ivory p-2 text-xs"><div className="flex items-center justify-between gap-1"><span className="truncate font-mono">{item.code}</span><span className="capitalize text-warmGrey">{item.role}</span></div><div className="mt-1.5 flex gap-1"><button type="button" className="header-button flex-1" onClick={() => copyCode(item.code)}>{copiedCode === item.code ? 'Copied' : 'Copy'}</button><button type="button" className="header-button text-red-700" disabled={busy} onClick={() => revokeCode(item.id)}>Revoke</button></div></div>)}</div>}
                </div>}

                <div className="mt-4 border-t border-sand pt-3"><h4 className="text-sm font-semibold">Join team with code</h4><div className="mt-2 flex gap-2"><input className="min-w-0 flex-1 rounded-lg border border-sand px-2 py-2 text-xs" placeholder="Invitation code" value={acceptCode} onChange={e => setAcceptCode(e.target.value)} /><button type="button" className="header-button" disabled={busy} onClick={accept}>Join</button></div></div>
            </aside>

            <main className="space-y-4"><h3 className="font-semibold text-mutedNavy">Requirement discussions</h3>
                {!isViewer && <div className="rounded-xl border border-sand p-3"><input className="w-full rounded-lg border border-sand px-3 py-2 text-sm" placeholder="Discussion title" value={discussionTitle} onChange={e => setDiscussionTitle(e.target.value)} /><input className="mt-2 w-full rounded-lg border border-sand px-3 py-2 text-sm" placeholder="Requirement ID (optional)" value={requirementId} onChange={e => setRequirementId(e.target.value)} /><textarea className="mt-2 min-h-20 w-full rounded-lg border border-sand px-3 py-2 text-sm" placeholder="Share feedback or an implementation concern" value={discussionBody} onChange={e => setDiscussionBody(e.target.value)} /><button type="button" className="header-button header-button-primary mt-2" onClick={postDiscussion} disabled={busy}>Start discussion</button></div>}
                {discussions.map(thread => <article key={thread.id} className="rounded-xl border border-sand p-3"><div className="flex justify-between gap-2"><div><h4 className="font-semibold">{thread.title}</h4>{thread.requirement_id && <p className="text-xs text-green-800">Requirement: {thread.requirement_id}</p>}</div><span className="text-xs">{thread.resolved ? 'Resolved' : 'Open'}</span></div>
                    <div className="mt-3 space-y-2">{thread.messages?.map(message => <div key={message.id} className="rounded-lg bg-ivory p-2 text-sm"><p>{message.body}</p><p className="mt-1 text-xs text-warmGrey">{message.author_name} · {new Date(message.created_at).toLocaleString()}</p></div>)}</div>
                    {!thread.resolved && !isViewer && <><div className="mt-3 flex gap-2"><input className="min-w-0 flex-1 rounded-lg border border-sand px-3 py-2 text-sm" placeholder="Reply" value={messageDraft[thread.id] || ''} onChange={e => setMessageDraft({ ...messageDraft, [thread.id]: e.target.value })} /><button type="button" className="header-button" onClick={() => postReply(thread.id)}>Reply</button></div><details className="mt-2 text-xs"><summary className="cursor-pointer font-semibold">Convert into action</summary><div className="mt-2 flex flex-wrap gap-1">{[['proposed_requirement', 'Proposed requirement'], ['team_decision', 'Team decision'], ['development_task', 'Development task'], ['client_clarification', 'Client question'], ['technical_decision', 'Technical decision'], ['pending_issue', 'Pending issue']].map(([kind, label]) => <button type="button" key={kind} className="header-button" onClick={() => convert(thread.id, kind)}>{label}</button>)}</div></details><button type="button" className="mt-2 text-xs font-semibold text-green-800" onClick={() => resolveDiscussion(thread.id).then(() => refresh()).catch(e => setError(e.message))}>Resolve discussion</button></>}</article>)}
            </main>

            <aside className="space-y-5"><section className="rounded-xl border border-sand p-3"><h3 className="font-semibold text-mutedNavy">Tasks</h3>
                {!isViewer && <>
                    <input className="mt-2 w-full rounded-lg border border-sand px-2 py-2 text-sm" placeholder="Task title" value={task.title} onChange={e => setTask({ ...task, title: e.target.value })} />
                    <textarea className="mt-2 w-full rounded-lg border border-sand px-2 py-2 text-sm" placeholder="Description" value={task.description} onChange={e => setTask({ ...task, description: e.target.value })} />
                    <select className="mt-2 w-full rounded-lg border border-sand px-2 py-2 text-sm" value={task.priority} onChange={e => setTask({ ...task, priority: e.target.value })}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select>
                    <select className="mt-2 w-full rounded-lg border border-sand px-2 py-2 text-sm" value={task.assignee_id} onChange={e => setTask({ ...task, assignee_id: e.target.value })}><option value="">Unassigned</option>{members.map(member => <option key={member.id} value={member.id}>{member.name}</option>)}</select>
                    <input className="mt-2 w-full rounded-lg border border-sand px-2 py-2 text-sm" type="date" value={task.due_at} onChange={e => setTask({ ...task, due_at: e.target.value })} />
                    <button type="button" className="header-button header-button-primary mt-2 w-full" disabled={busy || !task.title.trim()} onClick={() => createProjectTask(project.id, { ...task, assignee_id: task.assignee_id ? Number(task.assignee_id) : null, due_at: task.due_at || null }).then(() => { setTask({ title: '', description: '', priority: 'medium', assignee_id: '', due_at: '' }); refresh() }).catch(e => setError(e.message))}>Create task</button>
                </>}
                <div className="mt-3 space-y-2">{tasks.map(t => <article key={t.id} className="rounded-lg bg-ivory p-2 text-xs"><strong>{t.title}</strong><p>{t.priority} · {t.status}{t.assignee_name ? ` · ${t.assignee_name}` : ''}</p><select className="mt-1 w-full rounded border border-sand p-1" value={t.status} disabled={isViewer || busy} onChange={e => updateProjectTask(t.id, e.target.value).then(() => refresh()).catch(err => setError(err.message))}>{['Not Started', 'In Progress', 'Completed', 'Blocked'].map(s => <option key={s}>{s}</option>)}</select></article>)}</div></section>
                <section className="rounded-xl border border-sand p-3"><h3 className="font-semibold text-mutedNavy">Proposed changes</h3>{changes.map(c => <article key={c.id} className="mt-2 rounded-lg bg-ivory p-2 text-xs"><strong>{c.kind}</strong><p>{c.proposed_content}</p><p className="mt-1 text-warmGrey">{c.status} · {c.reason}</p>{c.status === 'pending' && projectRole === 'owner' && <div className="mt-2 flex gap-2"><button type="button" className="header-button" onClick={() => decideChange(c.id, 'approve')}>Approve</button><button type="button" className="header-button" onClick={() => decideChange(c.id, 'reject')}>Reject</button></div>}</article>)}</section>
                <section className="rounded-xl border border-sand p-3"><h3 className="font-semibold text-mutedNavy">Notifications</h3>{notifications.slice(0, 8).map(n => <button type="button" key={n.id} className={`mt-2 block w-full rounded-lg p-2 text-left text-xs ${n.read ? 'bg-ivory' : 'bg-emerald-50'}`} onClick={() => markNotificationRead(n.id).then(() => refresh())}><strong>{n.title}</strong><p>{n.body}</p></button>)}</section>
            </aside>
        </div>
    </section>
}
