import React, { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { deleteRecord, listRecords } from '../api'

const statusOptions = ['ALL', 'PENDING', 'PROCESSING', 'EXTRACTED', 'NEEDS_REVIEW', 'REVIEWED', 'FAILED', 'EXPORTED']

export default function RecordsPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const batchId = searchParams.get('batch_id')
  const [records, setRecords] = useState([])
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('ALL')

  useEffect(() => {
    listRecords(batchId).then(setRecords).catch(() => setRecords([]))
  }, [batchId])

  const filtered = useMemo(() => {
    return records.filter((record) => {
      const text = `${record.student_name} ${record.phone} ${record.email} ${record.high_school} ${record.interested_major} ${record.aspiration_1}`.toLowerCase()
      const matchesQuery = text.includes(query.toLowerCase())
      const matchesStatus = status === 'ALL' || record.status === status
      return matchesQuery && matchesStatus
    })
  }, [records, query, status])

  const removeRecord = async (recordId) => {
    if (!window.confirm('Delete this record?')) return
    await deleteRecord(recordId)
    setRecords((current) => current.filter((record) => record.id !== recordId))
  }

  return (
    <div className="page">
      <div className="toolbar">
        <div>
          <h2 className="section-title">Danh sách phiếu</h2>
          <p className="subtle">Tìm kiếm, lọc trạng thái, mở từng phiếu để kiểm tra và sửa dữ liệu.</p>
        </div>
        <div className="controls">
          <input className="input" placeholder="Tìm họ tên, SĐT, Gmail, ngành..." value={query} onChange={(event) => setQuery(event.target.value)} />
          <select className="select" value={status} onChange={(event) => setStatus(event.target.value)}>
            {statusOptions.map((option) => <option key={option} value={option}>{option}</option>)}
          </select>
        </div>
      </div>

      <div className="table-card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Họ tên</th>
              <th>SĐT</th>
              <th>Gmail</th>
              <th>Nguyện vọng 1</th>
              <th>Trạng thái</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {filtered.map((record) => (
              <tr key={record.id}>
                <td>{record.student_name || '-'}</td>
                <td>{record.phone || '-'}</td>
                <td>{record.email || '-'}</td>
                <td>{record.aspiration_1 || '-'}</td>
                <td><span className="status-badge"><span className="status-dot" /> {record.status}</span></td>
                <td style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button className="button secondary" type="button" onClick={() => navigate(`/review/${record.id}`)}>Review</button>
                  <button className="button ghost" type="button" onClick={() => removeRecord(record.id)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {batchId ? <p className="muted" style={{ marginTop: 12 }}>Đang xem batch {batchId}</p> : null}
      <p className="muted" style={{ marginTop: 12 }}><Link to="/upload">Upload thêm ảnh/PDF</Link></p>
    </div>
  )
}
