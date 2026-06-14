import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listBatches } from '../api'
import { batchDetailText, batchSearchText, formatBatchDateTime } from '../batchDisplay'

const badgeStyles = {
  PENDING: '#475569',
  PROCESSING: '#92400e',
  COMPLETED: '#075985',
  EXTRACTED: '#075985',
  NEEDS_REVIEW: '#9a3412',
  REVIEWED: '#166534',
  FAILED: '#991b1b',
  EXPORTED: '#6d28d9',
}

export default function BatchListPage() {
  const navigate = useNavigate()
  const [batches, setBatches] = useState([])
  const [query, setQuery] = useState('')

  useEffect(() => {
    listBatches().then(setBatches).catch(() => setBatches([]))
  }, [])

  const filtered = useMemo(
    () => batches.filter((batch) => batchSearchText(batch).includes(query.toLowerCase())),
    [batches, query],
  )

  return (
    <div className="page">
      <div className="toolbar">
        <div>
          <h2 className="section-title">Batches</h2>
          <p className="subtle">Theo dõi tiến độ upload và mở từng batch để kiểm tra dữ liệu.</p>
        </div>
        <div className="controls">
          <input className="input" placeholder="Tìm batch" value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
      </div>

      <div className="table-card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Batch</th>
              <th>Chi tiết</th>
              <th>Tổng</th>
              <th>Đã xử lý</th>
              <th>Lỗi</th>
              <th>Trạng thái</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {filtered.map((batch) => (
              <tr key={batch.id}>
                <td>
                  <div className="batch-title">{batch.batch_name}</div>
                  <div className="batch-meta">Tạo lúc {formatBatchDateTime(batch.created_at)}</div>
                </td>
                <td>
                  <div className="batch-meta">{batchDetailText(batch)}</div>
                </td>
                <td>{batch.total_files}</td>
                <td>{batch.processed_files}</td>
                <td>{batch.failed_files}</td>
                <td>
                  <span className="status-badge" style={{ color: badgeStyles[batch.status] || '#171717' }}>
                    <span className="status-dot" /> {batch.status}
                  </span>
                </td>
                <td className="row-actions">
                  <button className="button secondary" type="button" onClick={() => navigate(`/records?batch_id=${batch.id}`)}>
                    Mở
                  </button>
                  <button className="button ghost" type="button" onClick={() => navigate(`/export?batch_id=${batch.id}`)}>
                    Export
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
