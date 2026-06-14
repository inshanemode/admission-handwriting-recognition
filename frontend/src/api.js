const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
export const AUTH_EXPIRED_EVENT = 'auth:expired'

export function getToken() {
  const token = localStorage.getItem('access_token')
  if (token) return token

  const profile = getUserProfile()
  if (profile?.access_token) {
    localStorage.setItem('access_token', profile.access_token)
    return profile.access_token
  }
  return ''
}

export function setSession(session) {
  localStorage.setItem('access_token', session.access_token)
  localStorage.setItem('user_profile', JSON.stringify(session))
}

export function clearSession() {
  localStorage.removeItem('access_token')
  localStorage.removeItem('user_profile')
}

export function getUserProfile() {
  const raw = localStorage.getItem('user_profile')
  if (!raw) return null

  try {
    return JSON.parse(raw)
  } catch {
    clearSession()
    return null
  }
}

async function request(path, options = {}) {
  const headers = new Headers(options.headers || {})
  const token = getToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`${API_URL}${path}`, { ...options, headers })
  if (!response.ok) {
    let message = 'Request failed'
    try {
      const payload = await response.json()
      message = payload.detail || payload.message || message
    } catch {
      message = response.statusText || message
    }
    if (response.status === 401) {
      clearSession()
      window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT, { detail: { message } }))
    }
    throw new Error(message)
  }
  if (response.status === 204) {
    return null
  }
  return response.json()
}

export function register(payload) {
  return request('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) })
}

export function login(payload) {
  return request('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) })
}

export function listBatches() {
  return request('/api/batches')
}

export function getBatch(batchId) {
  return request(`/api/batches/${batchId}`)
}

export function listRecords(batchId) {
  const query = batchId ? `?batch_id=${batchId}` : ''
  return request(`/api/records${query}`)
}

export function getRecord(recordId) {
  return request(`/api/records/${recordId}`)
}

export function updateRecord(recordId, payload) {
  return request(`/api/records/${recordId}`, { method: 'PUT', body: JSON.stringify(payload) })
}

export function reprocessRecord(recordId) {
  return request(`/api/records/${recordId}/reprocess`, { method: 'POST' })
}

export function deleteRecord(recordId) {
  return request(`/api/records/${recordId}`, { method: 'DELETE' })
}

export function uploadBatch({ batchName, files, onProgress }) {
  return new Promise((resolve, reject) => {
    const formData = new FormData()
    formData.append('batch_name', batchName)
    files.forEach((file) => formData.append('files', file))

    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_URL}/api/batches`)
    const token = getToken()
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    }
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100))
      }
    }
    xhr.onload = () => {
      try {
        const payload = xhr.responseText ? JSON.parse(xhr.responseText) : null
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(payload)
        } else {
          if (xhr.status === 401) {
            clearSession()
            window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT, { detail: { message: payload?.detail || 'Authentication required' } }))
          }
          reject(new Error(payload?.detail || payload?.message || `Upload failed (${xhr.status})`))
        }
      } catch (error) {
        reject(new Error(xhr.responseText || error.message || `Upload failed (${xhr.status})`))
      }
    }
    xhr.onerror = () => reject(new Error('Upload failed'))
    xhr.send(formData)
  })
}

export function listExports() {
  return request('/api/exports')
}

export function exportBatch(batchId) {
  return request(`/api/exports/batches/${batchId}`, { method: 'POST' })
}

export function downloadExport(exportId) {
  return `${API_URL}/api/exports/${exportId}/download`
}

export async function downloadExportFile(exportId, fileName = 'export.xlsx') {
  const headers = new Headers()
  const token = getToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  const response = await fetch(downloadExport(exportId), { headers })
  if (!response.ok) {
    let message = 'Download failed'
    try {
      const payload = await response.json()
      message = payload.detail || payload.message || message
    } catch {
      message = response.statusText || message
    }
    if (response.status === 401) {
      clearSession()
      window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT, { detail: { message } }))
    }
    throw new Error(message)
  }

  const blob = await response.blob()
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(url)
}

export function apiMediaUrl(path) {
  if (!path) return ''
  return `${API_URL}${path}`
}
