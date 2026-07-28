export const PROPOSAL_STATUSES = [
  'Draft',
  'Under Review',
  'Approved',
  'Sent to Client',
  'Archived',
]

export const STATUS_TRANSITIONS = {
  Draft: ['Under Review'],
  'Under Review': ['Approved', 'Draft'],
  Approved: ['Sent to Client', 'Under Review'],
  'Sent to Client': ['Archived'],
  Archived: [],
}

export function statusClass(status) {
  if (!status) return 'status-draft'
  return `status-${String(status).toLowerCase().replace(/\s+/g, '-')}`
}

export function formatProposalStatus(status) {
  return status || 'Draft'
}

export function getAllowedStatusOptions(currentStatus, serverTransitions = null) {
  const current = formatProposalStatus(currentStatus)
  const transitions = Array.isArray(serverTransitions) && serverTransitions.length >= 0
    ? serverTransitions
    : (STATUS_TRANSITIONS[current] || [])
  return [current, ...transitions.filter((option) => option !== current)]
}
