import React, { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { downloadExportFile, exportBatch, listBatches } from '../api'
import { batchDetailText, batchDisplayName, formatBatchDateTime } from '../batchDisplay'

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
  const [searchParams] = useSearchParams()
  const batchIdFromUrl = searchParams.get('batch_id')
  const [batches, setBatches] = useState([])
  const [selectedBatch, setSelectedBatch] = useState('')
  const [exportFile, setExportFile] = useState(null)
  const [message, setMessage] = useState('')
  const [exporting, setExporting] = useState(false)
  const [downloading, setDownloading] = useState(false)

  useEffect(() => {
    listBatches().then((items) => {
      setBatches(items)
      const requestedBatch = items.find((batch) => String(batch.id) === batchIdFromUrl)
      if (requestedBatch) {
        setSelectedBatch(String(requestedBatch.id))
      } else if (items[0]) {
        setSelectedBatch(String(items[0].id))
      }
    }).catch(() => setBatches([]))
  }, [batchIdFromUrl])

  const selectedBatchDetails = batches.find((batch) => String(batch.id) === selectedBatch)

  const createExport = async () => {
    if (!selectedBatch) return
    setExporting(true)
    setMessage('')
    try {
      const result = await exportBatch(selectedBatch)
      setExportFile(result)
      setMessage('Đã tạo file Excel thành công.')
    } catch (error) {
      setMessage(error.message)
    } finally {
      setExporting(false)
    }
  }

  const downloadFile = async () => {
    if (!exportFile) return
    setDownloading(true)
    setMessage('')
    try {
      await downloadExportFile(exportFile.id, exportFile.file_name)
      setMessage('Đã tải file Excel thành công.')
    } catch (error) {
      setMessage(error.message)
    } finally {
      setDownloading(false)
    }
  }

  return (
    <div className="page">
      <div className="hero-card hero-card-logo">
        <div className="hero-copy">
          <h2>Xuất Excel</h2>
          <p className="subtle">Chọn batch đã upload, tạo file Excel đúng các trường của mẫu phiếu, rồi tải xuống.</p>
        </div>
        <div className="hero-logo-panel" aria-label="Shane logo">
          <img src="/shane-logo.png" alt="Shane logo" />
        </div>
      </div>

      <div className="grid-2">
        <div className="form-card">
          <label>
            Batch
            <select className="select" value={selectedBatch} onChange={(event) => setSelectedBatch(event.target.value)}>
              {batches.map((batch) => (
                <option key={batch.id} value={batch.id}>
                  {batchDisplayName(batch)} - {batchDetailText(batch)}
                </option>
              ))}
            </select>
          </label>
          {selectedBatchDetails ? (
            <div className="batch-summary">
              <div className="batch-title">{selectedBatchDetails.batch_name}</div>
              <div className="batch-meta">Tạo lúc {formatBatchDateTime(selectedBatchDetails.created_at)}</div>
              <div className="batch-meta">{batchDetailText(selectedBatchDetails)}</div>
            </div>
          ) : null}
          <div className="inline-actions">
            <button className="button" type="button" onClick={createExport} disabled={exporting || !selectedBatch}>
              {exporting ? 'Đang tạo...' : 'Tạo file export'}
            </button>
            {exportFile ? (
              <button className="button secondary" type="button" onClick={downloadFile} disabled={downloading}>
                {downloading ? 'Đang tải...' : `Tải ${exportFile.file_name}`}
              </button>
            ) : null}
          </div>
          {message ? <div className={`alert ${message.toLowerCase().includes('thành công') ? 'success' : ''}`}>{message}</div> : null}
        </div>

        <div className="panel">
          <h3 style={{ marginTop: 0 }}>Cột Excel</h3>
          <ul className="subtle excel-columns">
            {excelColumns.map((column) => <li key={column}>{column}</li>)}
          </ul>
        </div>
      </div>
    </div>
  )
}
