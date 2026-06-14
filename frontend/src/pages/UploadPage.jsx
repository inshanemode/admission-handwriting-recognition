import React, { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { uploadBatch } from '../api'
import { defaultBatchName } from '../batchDisplay'

export default function UploadPage() {
  const navigate = useNavigate()
  const [batchName, setBatchName] = useState(defaultBatchName())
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
      setMessage('Vui lòng chọn ít nhất một ảnh hoặc PDF.')
      return
    }
    setLoading(true)
    setMessage('')
    setProgress(0)
    try {
      const result = await uploadBatch({ batchName, files, onProgress: setProgress })
      setMessage(`Đã tạo batch ${result.batch.id} với ${result.records.length} phiếu.`)
      navigate(`/records?batch_id=${result.batch.id}`)
    } catch (error) {
      setMessage(error.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page">
      <div className="hero-card hero-card-logo">
        <div className="hero-copy">
          <h2>Upload ảnh/PDF phiếu đăng ký</h2>
          <p className="subtle">Tải nhiều ảnh hoặc PDF trong một lượt. Hệ thống lưu file gốc, tách PDF thành ảnh, xử lý ảnh, gửi Vision LLM và tạo dữ liệu để bạn review trước khi xuất Excel.</p>
        </div>
        <div className="hero-logo-panel" aria-label="Shane logo">
          <img src="/shane-logo.png" alt="Shane logo" />
        </div>
      </div>

      <div className="grid-2">
        <div className="form-card">
          <label>
            Tên batch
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
            <h3>Kéo thả ảnh vào đây</h3>
            <p className="subtle">Chọn JPG/PNG hoặc PDF.</p>
            <input className="input" type="file" accept="image/*,.pdf,application/pdf" multiple onChange={(event) => handleFiles(event.target.files)} />
          </div>
          <div className="stack-form" style={{ marginTop: 18 }}>
            <div className="muted">Số file đã chọn: {fileCount}</div>
            <div className="status-badge">Tiến độ upload: {progress}%</div>
            <button className="button" type="button" onClick={submit} disabled={loading}>
              {loading ? 'Đang xử lý...' : 'Tạo batch'}
            </button>
            {message ? <div className={`alert ${message.includes('Đã tạo batch') ? 'success' : ''}`}>{message}</div> : null}
          </div>
        </div>

        <div className="panel">
          <h3 style={{ marginTop: 0 }}>Luồng xử lý</h3>
          <div className="panel-grid">
            <div className="stat"><span>1. Upload</span><strong>Nhiều file</strong></div>
            <div className="stat"><span>2. Tiền xử lý</span><strong>Cắt / căn chỉnh</strong></div>
            <div className="stat"><span>3. Vision</span><strong>Đọc JSON</strong></div>
            <div className="stat"><span>4. Export</span><strong>Excel</strong></div>
          </div>
        </div>
      </div>
    </div>
  )
}
