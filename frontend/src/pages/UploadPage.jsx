import React, { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { uploadBatch } from '../api'

export default function UploadPage() {
  const navigate = useNavigate()
  const [batchName, setBatchName] = useState(`Batch ${new Date().toLocaleDateString()}`)
  const [files, setFiles] = useState([])
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState(0)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const fileCount = useMemo(() => files.length, [files])

  const handleFiles = (selectedFiles) => {
    setFiles(Array.from(selectedFiles || []))
  }

  const submit = async () => {
    if (!files.length) {
      setMessage('Please choose at least one image or PDF.')
      return
    }
    setLoading(true)
    setMessage('')
    setProgress(0)
    try {
      const result = await uploadBatch({ batchName, files, onProgress: setProgress })
      setMessage(`Created batch ${result.batch.id} with ${result.records.length} records.`)
      navigate(`/records?batch_id=${result.batch.id}`)
    } catch (error) {
      setMessage(error.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page">
      <div className="hero-card">
        <h2>Upload ảnh/PDF phiếu đăng ký</h2>
        <p className="subtle">Có thể upload vài chục đến vài trăm ảnh hoặc PDF. Backend lưu file gốc, tách PDF thành ảnh, xử lý ảnh, gửi Vision LLM và tạo dữ liệu để review trước khi xuất Excel.</p>
      </div>

      <div className="grid-2">
        <div className="form-card">
          <label>
            Batch name
            <input className="input" value={batchName} onChange={(event) => setBatchName(event.target.value)} />
          </label>
          <div
            className={`dropzone ${dragging ? 'dragging' : ''}`}
            onDragOver={(event) => {
              event.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault()
              setDragging(false)
              handleFiles(event.dataTransfer.files)
            }}
          >
            <h3>Drag & drop images here</h3>
            <p className="subtle">Chọn JPG/PNG hoặc PDF.</p>
            <input className="input" type="file" accept="image/*,.pdf,application/pdf" multiple onChange={(event) => handleFiles(event.target.files)} />
          </div>
          <div style={{ marginTop: 18, display: 'grid', gap: 10 }}>
            <div className="muted">Selected files: {fileCount}</div>
            <div className="status-badge">Upload progress: {progress}%</div>
            <button className="button" type="button" onClick={submit} disabled={loading}>
              {loading ? 'Processing...' : 'Create batch'}
            </button>
            {message ? <div className={`alert ${message.includes('Created batch') ? 'success' : ''}`}>{message}</div> : null}
          </div>
        </div>

        <div className="panel">
          <h3 style={{ marginTop: 0 }}>Processing flow</h3>
          <div className="panel-grid">
            <div className="stat"><span>1. Upload</span><strong>Multi-file</strong></div>
            <div className="stat"><span>2. Preprocess</span><strong>Crop / align</strong></div>
            <div className="stat"><span>3. Vision</span><strong>JSON parse</strong></div>
            <div className="stat"><span>4. Export</span><strong>Excel</strong></div>
          </div>
        </div>
      </div>
    </div>
  )
}
