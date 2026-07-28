export const ACTIVITY_ACTIONS = [
  '',
  'LOGIN',
  'LOGOUT',
  'CREATE_USER',
  'DELETE_USER',
  'GENERATE_PROPOSAL',
  'UPDATE_PROPOSAL',
  'DELETE_PROPOSAL',
  'STATUS_CHANGED',
  'DOWNLOAD_PDF',
]

export function actionClass(action) {
  if (!action) return ''
  return `activity-action-${String(action).toLowerCase().replace(/_/g, '-')}`
}

export function formatActionLabel(action) {
  if (!action) return 'All actions'
  return String(action).replace(/_/g, ' ')
}

export function formatRole(role) {
  if (role === 'ADMIN') return 'Administrator'
  if (role === 'PRESALES_ENGINEER') return 'Presales Engineer'
  return role || '—'
}

export function formatActivityDate(value) {
  if (!value) return '—'
  return new Date(value).toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function formatEntityLabel(item) {
  if (!item?.entityType && !item?.entity_type) return '—'
  const type = item.entityType || item.entity_type
  const id = item.entityId || item.entity_id
  if (!id) return type
  return `${type}: ${id.slice(0, 8)}…`
}
