import axios from 'axios'

const API_BASE = import.meta.env.VITE_API_BASE || ''
const TOKEN_KEY = 'prologic_access_token'

let unauthorizedHandler = null
let sessionExpiredMessage = null

export function getSessionExpiredMessage() {
  return sessionExpiredMessage
}

export function clearSessionExpiredMessage() {
  sessionExpiredMessage = null
}

export const api = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
})

function decodeJwtPayload(token) {
  try {
    const segment = token.split('.')[1]
    if (!segment) return null
    const normalized = segment.replace(/-/g, '+').replace(/_/g, '/')
    const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, '=')
    return JSON.parse(atob(padded))
  } catch {
    return null
  }
}

export function isTokenExpired(token) {
  const payload = decodeJwtPayload(token)
  if (!payload?.exp) return true
  return Date.now() >= payload.exp * 1000
}

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token) {
  if (!token) {
    clearStoredToken()
    return
  }
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearStoredToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler
}

function handleUnauthorized() {
  sessionExpiredMessage = 'Your session expired, please log in again.'
  clearStoredToken()
  if (typeof unauthorizedHandler === 'function') {
    unauthorizedHandler(sessionExpiredMessage)
  }
}

api.interceptors.request.use((config) => {
  const token = getStoredToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status
    const requestUrl = String(error?.config?.url || '')
    const isAuthEntrypoint =
      requestUrl.includes('/api/v1/auth/login') ||
      requestUrl.includes('/api/v1/auth/register')

    if (status === 401 && !isAuthEntrypoint) {
      handleUnauthorized()
    }

    return Promise.reject(error)
  },
)

export async function restoreSession() {
  const token = getStoredToken()
  if (!token) {
    return null
  }

  if (isTokenExpired(token)) {
    clearStoredToken()
    return null
  }

  try {
    const user = await fetchCurrentUser()
    return user
  } catch (error) {
    if (error?.response?.status === 401) {
      clearStoredToken()
      return null
    }
    throw error
  }
}

export async function loginRequest(email, password) {
  const response = await api.post('/api/v1/auth/login', { email, password })
  return response.data
}

export async function registerRequest(fullName, email, password) {
  const response = await api.post('/api/v1/auth/register', {
    fullName,
    email,
    password,
  })
  return response.data
}

export async function fetchCurrentUser() {
  const response = await api.get('/api/v1/auth/me')
  return response.data.user
}

export async function logoutRequest() {
  try {
    await api.post('/api/v1/auth/logout')
  } catch {
    // Token may already be invalid — still clear locally.
  }
  clearStoredToken()
}

export async function fetchUsers() {
  const response = await api.get('/api/v1/auth/users')
  return response.data.users || []
}

export async function deleteUserRequest(userId) {
  const response = await api.delete(`/api/v1/auth/users/${userId}`)
  return response.data
}

export async function createUserRequest({ fullName, email, password, role }) {
  const response = await api.post('/api/v1/auth/users', {
    fullName,
    email,
    password,
    role,
  })
  return response.data
}

export async function updateProposalStatus(proposalId, status) {
  const response = await api.patch(`/api/v1/proposals/${proposalId}/status`, { status })
  return response.data
}

export async function uploadCahierDesCharges(file) {
  try {
    const formData = new FormData()
    formData.append('file', file)
    const response = await api.post('/api/v1/documents/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error, 'Upload failed. Please try again.'))
  }
}

export async function fetchDashboard() {
  const response = await api.get('/api/v1/dashboard')
  return response.data
}

/** Alias endpoint matching management spec: GET /api/dashboard */
export async function fetchDashboardAlias() {
  const response = await api.get('/api/dashboard')
  return response.data
}

export async function fetchActivityLog({
  page = 1,
  pageSize = 20,
  search,
  action,
  date,
  userId,
} = {}) {
  const response = await api.get('/api/v1/activity', {
    params: {
      page,
      pageSize,
      search,
      action,
      date,
      userId,
    },
  })
  return response.data
}

export function getApiErrorMessage(error, fallback = 'Something went wrong.') {
  const data = error?.response?.data
  if (!data) return error?.message || fallback
  if (typeof data.detail === 'string') return data.detail
  if (data.error?.message) return data.error.message
  if (typeof data.message === 'string') return data.message
  return fallback
}

async function parseBlobErrorMessage(blob) {
  try {
    const text = await blob.text()
    const data = JSON.parse(text)
    return data?.error?.message || data?.detail || null
  } catch {
    return null
  }
}

export async function fetchProposalPdfBlob(proposalId) {
  try {
    const response = await api.get(`/api/v1/proposals/${proposalId}/pdf`, {
      responseType: 'blob',
    })

    const blob = response.data
    if (blob.type === 'application/json') {
      const message = await parseBlobErrorMessage(blob)
      throw new Error(message || 'Failed to download PDF.')
    }

    return blob
  } catch (error) {
    const blob = error?.response?.data
    if (blob instanceof Blob && blob.type === 'application/json') {
      const message = await parseBlobErrorMessage(blob)
      throw new Error(message || 'Failed to download PDF.')
    }
    throw new Error(getApiErrorMessage(error, 'Failed to download PDF.'))
  }
}

export async function openProposalPdf({ proposalId, filename = 'proposal.pdf' }) {
  const blob = await fetchProposalPdfBlob(proposalId)
  const pdfBlob = blob.type === 'application/pdf'
    ? blob
    : new Blob([blob], { type: 'application/pdf' })
  const objectUrl = URL.createObjectURL(pdfBlob)

  const opened = window.open(objectUrl, '_blank', 'noopener,noreferrer')
  if (!opened) {
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
  }

  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000)
}

export { TOKEN_KEY, API_BASE }
