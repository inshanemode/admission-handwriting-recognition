import React, { useEffect, useState } from 'react'
import { downloadExport, exportBatch, listBatches } from '../api'

const excelColumns = [
  'STT',
  'Họ tên',
  'Ngày sinh',
  'Số điện thoại',
  'Gmail',
  'Địa chỉ thường trú',
  'Phường/Xã',
  'Tỉnh/Thành phố',
  'Trường THPT',
  'Ngành quan tâm',
  'Nguyện vọng 1',
  'Nguyện vọng 2',
  'Nguyện vọng 3',
  'Ghi chú',
  'Trạng thái kiểm tra',
  'Tên ảnh nguồn',
]

export default function ExportPage() {
  const [batches, setBatches] = useState([])
  const [selectedBatch, setSelectedBatch] = useState('')
  const [exportFile, setExportFile] = useState(null)
  const [message, setMessage] = useState('')

  useEffect(() => {
    listBatches().then((items) => {
      setBatches(items)
      if (items[0]) {
        setSelectedBatch(String(items[0].id))
      }
    }).catch(() => setBatches([]))
  }, [])

  const createExport = async () => {
    if (!selectedBatch) return
    setMessage('')
    const result = await exportBatch(selectedBatch)
    setExportFile(result)
    setMessage('Excel export created successfully.')
  }

  return (
    <div className="page">
      <div className="hero-card">
        <h2>Xuất Excel</h2>
        <p className="subtle">Chọn batch đã upload, tạo file Excel đúng trường của mẫu phiếu, rồi tải xuống.</p>
      </div>

      <div className="grid-2">
        <div className="form-card">
          <label>
            Batch
            <select className="select" value={selectedBatch} onChange={(event) => setSelectedBatch(event.target.value)}>
              {batches.map((batch) => <option key={batch.id} value={batch.id}>{batch.batch_name}</option>)}
            </select>
          </label>
          <button className="button" type="button" onClick={createExport} style={{ marginTop: 16 }}>Create export</button>
          {message ? <div className="alert success">{message}</div> : null}
          {exportFile ? (
            <a className="button secondary" href={downloadExport(exportFile.id)} style={{ display: 'inline-flex', marginTop: 12 }}>
              Download {exportFile.file_name}
            </a>
          ) : null}
        </div>

        <div className="panel">
          <h3 style={{ marginTop: 0 }}>Cột Excel</h3>
          <ul className="subtle" style={{ lineHeight: 1.8 }}>
            {excelColumns.map((column) => <li key={column}>{column}</li>)}
          </ul>
        </div>
      </div>
    </div>
  )
}
