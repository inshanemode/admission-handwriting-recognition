import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listBatches } from '../api'

const badgeStyles = {
  PENDING: '#94a3b8',
  PROCESSING: '#f59e0b',
  COMPLETED: '#38bdf8',
  EXTRACTED: '#38bdf8',
  NEEDS_REVIEW: '#f97316',
  REVIEWED: '#22c55e',
  FAILED: '#ef4444',
  EXPORTED: '#a78bfa',
}

export default function BatchListPage() {
  const navigate = useNavigate()
  const [batches, setBatches] = useState([])
  const [query, setQuery] = useState('')

  useEffect(() => {
    listBatches().then(setBatches).catch(() => setBatches([]))
  }, [])

  const filtered = useMemo(
    () => batches.filter((batch) => batch.batch_name.toLowerCase().includes(query.toLowerCase())),
    [batches, query],
  )

  return (
    <div className="page">
      <div className="toolbar">
        <div>
          <h2 className="section-title">Batches</h2>
          <p className="subtle">Track upload progress and open a batch to inspect its records.</p>
        </div>
        <div className="controls">
          <input className="input" placeholder="Search batch" value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
      </div>

      <div className="table-card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Batch</th>
              <th>Total</th>
              <th>Processed</th>
              <th>Failed</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {filtered.map((batch) => (
              <tr key={batch.id}>
                <td>{batch.batch_name}</td>
                <td>{batch.total_files}</td>
                <td>{batch.processed_files}</td>
                <td>{batch.failed_files}</td>
                <td>
                  <span className="status-badge" style={{ color: badgeStyles[batch.status] || '#fff' }}>
                    <span className="status-dot" /> {batch.status}
                  </span>
                </td>
                <td>
                  <button className="button secondary" type="button" onClick={() => navigate(`/records?batch_id=${batch.id}`)}>
                    Open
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
