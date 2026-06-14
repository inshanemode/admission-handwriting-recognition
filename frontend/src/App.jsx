import React, { useEffect, useState } from 'react'
import { Navigate, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { AUTH_EXPIRED_EVENT, clearSession, getUserProfile } from './api'
import LoginPage from './pages/LoginPage'
import UploadPage from './pages/UploadPage'
import BatchListPage from './pages/BatchListPage'
import RecordsPage from './pages/RecordsPage'
import ReviewPage from './pages/ReviewPage'
import ExportPage from './pages/ExportPage'

function RequireAuth({ children }) {
  const session = getUserProfile()
  if (!session?.access_token) {
    return <Navigate to="/login" replace />
  }
  return children
}

function Shell({ children, session, onLogout }) {
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-block">
          <div className="brand-mark">SB</div>
          <div>
            <h1>SB Studio</h1>
            <p>Upload, trích xuất, rà soát và xuất Excel.</p>
          </div>
        </div>
        <nav className="nav-links">
          <NavLink to="/upload">Upload</NavLink>
          <NavLink to="/batches">Batches</NavLink>
          <NavLink to="/records">Phiếu</NavLink>
          <NavLink to="/export">Export</NavLink>
        </nav>
        <div className="topbar-actions">
          <div className="user-chip">
            <strong>{session?.full_name || 'Guest'}</strong>
            <span>{session?.email || ''}</span>
          </div>
          <button className="button secondary" onClick={onLogout}>Đăng xuất</button>
        </div>
      </header>
      <main className="main-panel">{children}</main>
    </div>
  )
}

export default function App() {
  const [session, setSession] = useState(getUserProfile())
  const [loginMessage, setLoginMessage] = useState('')
  const navigate = useNavigate()

  useEffect(() => {
    setSession(getUserProfile())

    const handleAuthExpired = (event) => {
      setSession(null)
      setLoginMessage(event.detail?.message || 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.')
      navigate('/login', { replace: true })
    }

    window.addEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired)
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired)
  }, [navigate])

  const logout = () => {
    clearSession()
    setSession(null)
    navigate('/login')
  }

  return (
    <Routes>
      <Route path="/login" element={<LoginPage onLogin={setSession} message={loginMessage} onClearMessage={() => setLoginMessage('')} />} />
      <Route
        path="/*"
        element={
          <RequireAuth>
            <Shell session={session} onLogout={logout}>
              <Routes>
                <Route path="/" element={<Navigate to="/upload" replace />} />
                <Route path="/upload" element={<UploadPage />} />
                <Route path="/batches" element={<BatchListPage />} />
                <Route path="/records" element={<RecordsPage />} />
                <Route path="/review/:recordId" element={<ReviewPage />} />
                <Route path="/export" element={<ExportPage />} />
              </Routes>
            </Shell>
          </RequireAuth>
        }
      />
    </Routes>
  )
}
