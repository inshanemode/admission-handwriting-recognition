import React, { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { apiMediaUrl, getRecord, reprocessRecord, updateRecord } from '../api'

const reviewFields = [
  ['student_name', 'Họ tên'],
  ['date_of_birth', 'Ngày sinh'],
  ['phone', 'Số điện thoại'],
  ['email', 'Gmail'],
  ['permanent_address', 'Địa chỉ thường trú'],
  ['ward_commune', 'Phường/Xã'],
  ['province_city', 'Tỉnh/Thành phố'],
  ['high_school', 'Trường THPT'],
  ['interested_major', 'Ngành quan tâm'],
  ['aspiration_1', 'Nguyện vọng 1'],
  ['aspiration_2', 'Nguyện vọng 2'],
  ['aspiration_3', 'Nguyện vọng 3'],
]

export default function ReviewPage() {
  const { recordId } = useParams()
  const navigate = useNavigate()
  const [record, setRecord] = useState(null)
  const [form, setForm] = useState({})
  const [saving, setSaving] = useState(false)
  const [reprocessing, setReprocessing] = useState(false)
  const [message, setMessage] = useState('')

  useEffect(() => {
    getRecord(recordId).then((payload) => {
      setRecord(payload)
      setForm(payload)
    })
  }, [recordId])

  const setField = (field, value) => setForm((current) => ({ ...current, [field]: value }))
  const validationErrors = new Set(record?.validation_errors || [])
  const riskFields = new Set(record?.risk_fields || [])
  const conflictFields = new Set(record?.conflict_fields || [])
  const rereadFields = new Set(record?.reread_fields || [])

  const fieldState = (field) => {
    if (validationErrors.has(field)) return ['Lỗi validate', '#fca5a5']
    if (conflictFields.has(field)) return ['AI bất đồng', '#fdba74']
    if (riskFields.has(field)) return ['Cần kiểm tra', '#fbbf25']
    if (rereadFields.has(field)) return ['Đã đọc lại', '#bfdbfe']
    return ['', 'transparent']
  }

  const save = async () => {
    setSaving(true)
    setMessage('')
    try {
      const updated = await updateRecord(recordId, {
        student_name: form.student_name || '',
        date_of_birth: form.date_of_birth || '',
        phone: form.phone,
        email: form.email,
        permanent_address: form.permanent_address || '',
        ward_commune: form.ward_commune || '',
        province_city: form.province_city || '',
        high_school: form.high_school || '',
        interested_major: form.interested_major || '',
        aspiration_1: form.aspiration_1 || '',
        aspiration_2: form.aspiration_2 || '',
        aspiration_3: form.aspiration_3 || '',
        note: form.note,
        uncertain_fields: form.uncertain_fields,
        status: 'REVIEWED',
      })
      setRecord(updated)
      setForm(updated)
      setMessage('Đã lưu phiếu và đánh dấu là đã review.')
    } catch (error) {
      setMessage(error.message)
    } finally {
      setSaving(false)
    }
  }

  const reprocess = async () => {
    setReprocessing(true)
    setMessage('')
    try {
      const updated = await reprocessRecord(recordId)
      setRecord(updated)
      setForm(updated)
      setMessage('Đã xử lý lại phiếu. Vui lòng kiểm tra các trường một lần nữa.')
    } catch (error) {
      setMessage(error.message)
    } finally {
      setReprocessing(false)
    }
  }

  if (!record) {
    return <div className="page"><div className="panel">Đang tải phiếu...</div></div>
  }

  return (
    <div className="page">
      <div className="toolbar">
        <div>
          <h2 className="section-title">Review phiếu #{record.id}</h2>
          <p className="subtle">Ảnh nằm bên trái, dữ liệu có thể chỉnh sửa nằm bên phải.</p>
        </div>
        <button className="button secondary" type="button" onClick={() => navigate(-1)}>Quay lại</button>
      </div>

      <div className="review-layout">
        <div className="image-frame">
          <img src={apiMediaUrl(record.processed_image_url || record.source_image_url)} alt="Scholarship form" />
        </div>
        <div className="form-card">
          {record.processing_error ? <div className="alert">Lỗi Vision: {record.processing_error}</div> : null}
          {(record.validation_errors?.length || record.risk_fields?.length || record.conflict_fields?.length) ? (
            <div className="alert warning">
              Các trường cần kiểm tra: {[...(record.validation_errors || []), ...(record.risk_fields || []), ...(record.conflict_fields || [])].join(', ')}
            </div>
          ) : null}
          <div className="form-grid">
            {reviewFields.map(([field, label]) => {
              const [stateLabel, stateColor] = fieldState(field)
              return (
                <label key={field}>
                  <span className="field-label-row">
                    <span>{label}</span>
                    {stateLabel ? <span className="field-state" style={{ background: stateColor }}>{stateLabel}</span> : null}
                  </span>
                  <input
                    className="input"
                    style={{ borderColor: stateLabel ? '#171717' : undefined, background: stateLabel ? '#fffdf4' : undefined }}
                    value={form[field] || ''}
                    onChange={(event) => setField(field, event.target.value)}
                  />
                </label>
              )
            })}
            <label className="full-span">
              Ghi chú
              <textarea className="textarea" value={form.note || ''} onChange={(event) => setField('note', event.target.value)} />
            </label>
          </div>
          <div className="inline-actions">
            <button className="button" type="button" onClick={save} disabled={saving}>{saving ? 'Đang lưu...' : 'Lưu review'}</button>
            <button className="button ghost" type="button" onClick={reprocess} disabled={reprocessing}>{reprocessing ? 'Đang xử lý lại...' : 'Xử lý lại'}</button>
            <button className="button secondary" type="button" onClick={() => navigate(`/records?batch_id=${record.batch_id}`)}>Về batch</button>
          </div>
          {message ? <div className={`alert ${message.includes('Đã lưu') ? 'success' : ''}`}>{message}</div> : null}
        </div>
      </div>
    </div>
  )
}
