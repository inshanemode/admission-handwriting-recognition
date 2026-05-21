import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { login, register, setSession } from '../api'

export default function LoginPage({ onLogin, message = '', onClearMessage }) {
  const navigate = useNavigate()
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ full_name: '', email: '', password: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (event) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    onClearMessage?.()
    try {
      if (mode === 'register') {
        await register(form)
      }
      const session = await login({ email: form.email, password: form.password })
      const profile = { ...session, access_token: session.access_token }
      setSession(profile)
      onLogin(profile)
      navigate('/upload')
    } catch (submissionError) {
      setError(submissionError.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="brand-mark">SB</div>
        <h2 className="section-title">Scholarship Batch Studio</h2>
        <p className="subtle">Sign in to upload scholarship forms, review extracted data, and export Excel files.</p>
        {message ? <div className="alert">{message}</div> : null}
        <div style={{ display: 'flex', gap: 12, margin: '18px 0' }}>
          <button className={`button ${mode === 'login' ? '' : 'secondary'}`} onClick={() => { setMode('login'); onClearMessage?.() }} type="button">Login</button>
          <button className={`button ${mode === 'register' ? '' : 'secondary'}`} onClick={() => { setMode('register'); onClearMessage?.() }} type="button">Register</button>
        </div>
        <form onSubmit={handleSubmit} style={{ display: 'grid', gap: 14 }}>
          {mode === 'register' && (
            <label>
              Full name
              <input className="input" value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} required />
            </label>
          )}
          <label>
            Email
            <input className="input" type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} required />
          </label>
          <label>
            Password
            <input className="input" type="password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} required />
          </label>
          <button className="button" type="submit" disabled={loading}>
            {loading ? 'Please wait...' : mode === 'login' ? 'Login' : 'Create account'}
          </button>
        </form>
        {error ? <div className="alert">{error}</div> : null}
      </div>
    </div>
  )
}
