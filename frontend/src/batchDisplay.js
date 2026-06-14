export function shortBatchId(id) {
  return String(id || '').slice(0, 8)
}

export function formatBatchDateTime(value) {
  if (!value) return 'Chưa rõ thời gian'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Chưa rõ thời gian'

  return date.toLocaleString([], {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function defaultBatchName() {
  const date = new Date()
  const stamp = date.toLocaleString([], {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
  return `Batch ${stamp}`
}

export function batchDisplayName(batch) {
  if (!batch) return ''
  return `${batch.batch_name} - ${formatBatchDateTime(batch.created_at)}`
}

export function batchDetailText(batch) {
  if (!batch) return ''
  const total = Number(batch.total_files || 0)
  const processed = Number(batch.processed_files || 0)
  const failed = Number(batch.failed_files || 0)
  return `${processed}/${total} đã xử lý - ${failed} lỗi - ${batch.status} - #${shortBatchId(batch.id)}`
}

export function batchSearchText(batch) {
  return `${batchDisplayName(batch)} ${batchDetailText(batch)}`.toLowerCase()
}
