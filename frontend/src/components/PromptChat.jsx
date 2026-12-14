import React, { useEffect, useRef, useState } from 'react'

export default function PromptChat({ history = [], busy = false, error = '', onSend, backendStatus }) {
  const [message, setMessage] = useState('')
  const [pendingMessage, setPendingMessage] = useState('')
  const scrollRef = useRef(null)
  const nearBottom = useRef(true)
  const inputRef = useRef(null)
  useEffect(() => { if (nearBottom.current && scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight }, [history, busy])
  const connection = backendStatus?.state === 'connected' ? 'Backend connected' : backendStatus?.state === 'checking' ? 'Checking connection' : 'Backend offline'

  const submit = async (event) => {
    event.preventDefault()
    const text = message.trim()
    if (!text || busy) return
    setPendingMessage(text)
    try { if (await onSend(text)) setMessage('') } finally { setPendingMessage('') }
  }

  return <section className="chat-panel" aria-label="BriefReady AI conversation">
    <header className="chat-header"><span className={`assistant-mark ${busy ? 'is-thinking' : ''}`} aria-hidden="true"><svg viewBox="0 0 40 40" fill="none"><path d="M20 6v4" stroke="#a7f3d0" strokeWidth="2" /><circle cx="20" cy="5" r="2" fill="#f59e0b" /><rect x="6" y="11" width="28" height="24" rx="9" fill="#d1fae5" /><rect x="10" y="15" width="20" height="15" rx="6" fill="#064e3b" /><circle cx="16" cy="21" r="1.5" fill="#a7f3d0" /><circle cx="24" cy="21" r="1.5" fill="#a7f3d0" /><path d="M17 25q3 2.5 6 0" stroke="#a7f3d0" strokeWidth="1.4" strokeLinecap="round" /></svg></span><div><h2>BriefReady AI</h2><p><span className={`online-dot ${backendStatus?.state !== 'connected' ? 'is-offline' : ''}`} /> {connection}</p></div></header>
    <div className="chat-messages" ref={scrollRef} onScroll={event => { const el = event.currentTarget; nearBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80 }} aria-live="polite" aria-label="Conversation">
      <div className="chat-row"><span className="chat-role">AI</span><div className="chat-question">Tell me anything else about your project, or ask me to help clarify a detail. I’ll update your prompt as we go.</div></div>
      {history.map((entry, index) => <div key={index} className={`chat-row ${entry.role === 'user' ? 'user-row' : ''}`}>
        {entry.role === 'assistant' && <span className="chat-role">AI</span>}
        <div className={entry.role === 'user' ? 'chat-answer' : 'chat-question'}>{entry.content}</div>
      </div>)}
      {pendingMessage && <div className="chat-row user-row"><div className="chat-answer">{pendingMessage}</div></div>}
      {busy && <div className="chat-row"><span className="chat-role">AI</span><div className="chat-question chat-typing"><span className="sr-only">Thinking</span><i /><i /><i /></div></div>}
    </div>
    {error && <p role="alert" className="chat-error">{error}</p>}
    <form onSubmit={submit} className="chat-form"><label className="sr-only" htmlFor="chat-message">Message BriefReady AI</label><textarea ref={inputRef} id="chat-message" rows="2" maxLength={5000} value={message} onChange={e => { setMessage(e.target.value); e.target.style.height = 'auto'; e.target.style.height = `${Math.min(e.target.scrollHeight, 130)}px` }} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form.requestSubmit() } }} placeholder="Add a detail or ask a question…" disabled={busy} /><button aria-label="Send message" disabled={busy || !message.trim()}>{busy ? '…' : '➤'}</button></form>
    <p className="chat-hint">Enter to send · Shift + Enter for a new line</p>
  </section>
}
