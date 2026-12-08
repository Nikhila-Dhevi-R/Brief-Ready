import React, { useState } from 'react'
import { signIn, signUp } from '../services/api.js'
import { BrandMark } from './Header.jsx'

export default function AuthPage({ onSuccess, onBack }) {
  const [mode, setMode] = useState('login')
  const [values, setValues] = useState({ name: '', email: '', password: '', stage: 'student', username: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const change = (event) => setValues({ ...values, [event.target.name]: event.target.value })
  const submit = async (event) => {
    event.preventDefault(); setError(''); setBusy(true)
    try {
      const user = mode === 'signup' ? await signUp({ name: values.name, email: values.email, password: values.password, stage: values.stage }) : await signIn({ username: values.username, password: values.password })
      onSuccess(user)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const input = 'mt-2 w-full rounded-xl border border-sand bg-ivory px-4 py-3 text-charcoal focus:border-amberMuted focus:outline-none'
  return <main className="auth-page"><aside className="auth-brand"><BrandMark light /><div className="auth-brand-copy"><span>FROM REQUEST TO READY</span><h1>Clarity starts here.</h1><p>Bring the details together. Ask better questions. Start every project with confidence.</p><div className="auth-illustration" role="img" aria-label="A project request becoming a structured brief" /></div><small>AI-assisted insights. Human-led decisions.</small></aside><div className="auth-content"><button type="button" className="auth-back" onClick={onBack}>← Back to your request</button><div className="auth-card"><p className="auth-eyebrow">WELCOME TO BRIEFREADY</p><h1>{mode === 'login' ? 'Welcome back.' : 'Let’s get started.'}</h1><p>{mode === 'login' ? 'Sign in to continue analysing your request.' : 'Create an account to turn your ideas into a clear brief.'}</p><form onSubmit={submit} className="mt-6 space-y-4">
    {mode === 'signup' ? <><label className="block text-sm font-medium">Name<input className={input} name="name" value={values.name} onChange={change} required minLength={2} autoComplete="name" /></label><label className="block text-sm font-medium">Email address<input className={input} name="email" type="email" value={values.email} onChange={change} required autoComplete="email" /></label><label className="block text-sm font-medium">Your current journey<select className={input} name="stage" value={values.stage} onChange={change}><option value="student">Student</option><option value="startup">Startup</option></select></label></> : <label className="block text-sm font-medium">Username or email<input className={input} name="username" value={values.username} onChange={change} required autoComplete="username" /></label>}
    <label className="block text-sm font-medium">Password<input className={input} name="password" type="password" value={values.password} onChange={change} required minLength={mode === 'signup' ? 8 : 1} autoComplete={mode === 'signup' ? 'new-password' : 'current-password'} /></label>{error && <p role="alert" className="text-sm text-red-700">{error}</p>}<button disabled={busy} className="w-full rounded-xl bg-mutedNavy px-4 py-3 font-semibold text-white disabled:opacity-50">{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}</button></form><p className="mt-5 text-center text-sm">{mode === 'login' ? 'New to BriefReady?' : 'Already have an account?'} <button className="font-semibold text-green-800 underline" onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setError('') }}>{mode === 'login' ? 'Create an account' : 'Sign in'}</button></p></div></div></main>
}
