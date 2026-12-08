import React from 'react'

export function BrandMark({ light = false }) {
  return <span className={`brand-lockup ${light ? 'brand-light' : ''}`}><span className="brand-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none"><path d="M6 3h8l4 4v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round"/><path d="M14 3v5h4M8 14l2.3 2.3L15 11.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"/></svg></span><span>BriefReady</span></span>
}

export default function Header({ backendStatus, savedDraftsCount, showDrafts, onToggleDrafts, onNewProject, user, authChecking, onSignIn }) {
  const connected = backendStatus.state === 'connected'
  const checking = backendStatus.state === 'checking'
  const ready = connected && backendStatus.data?.gemini_configured
  const label = checking ? 'Checking connection' : ready ? 'API connected · Key configured' : connected ? 'API connected · Key missing' : 'Backend offline'
  return <header className="app-header"><div className="app-header-inner"><BrandMark /><div className="header-actions"><span className={`connection-label ${ready ? 'is-online' : ''}`}><span aria-hidden="true" />{label}</span><button type="button" className={`header-button ${showDrafts ? 'header-button-active' : ''}`} onClick={onToggleDrafts}>Saved drafts <span className="draft-count">{savedDraftsCount}</span></button><button type="button" onClick={onNewProject} className="header-button header-button-primary"><span aria-hidden="true">+</span> New project</button>{!authChecking && !user && <button type="button" onClick={onSignIn} className="header-button">Sign in / Sign up</button>}</div></div></header>
}
