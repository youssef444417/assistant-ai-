import { useEffect, useMemo, useState } from 'react'
import {
  createUserRequest,
  deleteUserRequest,
  fetchUsers,
  getApiErrorMessage,
} from '../services/api'
import ConfirmDialog from './ui/ConfirmDialog'
import TableSkeleton from './ui/TableSkeleton'
import './UserManagement.css'

const EMPTY_FORM = {
  fullName: '',
  email: '',
  password: '',
  role: 'PRESALES_ENGINEER',
}

function formatRole(role) {
  if (role === 'ADMIN') return 'Administrator'
  if (role === 'PRESALES_ENGINEER') return 'Presales Engineer'
  return role
}

export default function UserManagement({ currentUser, onBack, onNotify }) {
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showCreateModal, setShowCreateModal] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [formError, setFormError] = useState('')
  const [creating, setCreating] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const isFormValid = useMemo(() => (
    form.fullName.trim().length >= 2
    && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())
    && form.password.length >= 8
  ), [form])

  async function loadUsers() {
    setLoading(true)
    setError('')
    try {
      const data = await fetchUsers()
      setUsers(data)
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load users.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadUsers()
  }, [])

  function openCreateModal() {
    setForm(EMPTY_FORM)
    setFormError('')
    setShowCreateModal(true)
  }

  function closeCreateModal() {
    if (creating) return
    setShowCreateModal(false)
    setFormError('')
  }

  function handleFormChange(event) {
    const { name, value } = event.target
    setForm((prev) => ({ ...prev, [name]: value }))
  }

  async function handleCreateUser(event) {
    event.preventDefault()
    if (!isFormValid) return
    setFormError('')
    setCreating(true)

    try {
      const result = await createUserRequest({
        fullName: form.fullName.trim(),
        email: form.email.trim(),
        password: form.password,
        role: form.role,
      })

      setShowCreateModal(false)
      setForm(EMPTY_FORM)
      await loadUsers()
      onNotify?.({
        type: 'success',
        message: result.message || `User ${result.user?.email || form.email} created successfully.`,
      })
    } catch (err) {
      setFormError(getApiErrorMessage(err, 'Failed to create user.'))
    } finally {
      setCreating(false)
    }
  }

  function requestDelete(user) {
    setDeleteTarget(user)
  }

  async function confirmDeleteUser() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await deleteUserRequest(deleteTarget.id)
      await loadUsers()
      onNotify?.({ type: 'success', message: `User ${deleteTarget.email} deleted.` })
      setDeleteTarget(null)
    } catch (err) {
      const message = getApiErrorMessage(err, 'Failed to delete user.')
      setError(message)
      onNotify?.({ type: 'error', message })
    } finally {
      setDeleting(false)
    }
  }

  return (
    <section className="user-management-page saas-card">
      <div className="user-management-header">
        <div>
          <p className="proposal-hero-label">Administration</p>
          <h2>User Management</h2>
        </div>
        <div className="user-management-actions">
          <button type="button" className="btn-primary btn-sm" onClick={openCreateModal}>
            + Create User
          </button>
          <button type="button" className="btn-secondary btn-sm" onClick={onBack}>
            ← Back to Dashboard
          </button>
        </div>
      </div>

      {error && <p className="user-management-error">{error}</p>}
      {loading && <TableSkeleton rows={6} />}

      {!loading && (
        <div className="user-management-table-wrap">
          <table className="enterprise-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Role</th>
                <th>Last Login</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id}>
                  <td>{user.fullName}</td>
                  <td>{user.email}</td>
                  <td>{formatRole(user.role)}</td>
                  <td>{user.lastLogin ? new Date(user.lastLogin).toLocaleString() : '—'}</td>
                  <td>
                    {user.id !== currentUser?.id ? (
                      <button
                        type="button"
                        className="btn-secondary btn-sm btn-danger-outline"
                        onClick={() => requestDelete(user)}
                      >
                        Delete
                      </button>
                    ) : (
                      '—'
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {showCreateModal && (
        <div className="user-modal-overlay" onClick={closeCreateModal} role="presentation">
          <div
            className="user-modal saas-card"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-labelledby="create-user-title"
          >
            <div className="user-modal-header">
              <h3 id="create-user-title">Create User</h3>
              <button
                type="button"
                className="user-modal-close"
                onClick={closeCreateModal}
                aria-label="Close"
                disabled={creating}
              >
                ×
              </button>
            </div>

            <form className="user-create-form" onSubmit={handleCreateUser}>
              <label className={`user-form-field form-field${form.fullName.trim().length > 0 && form.fullName.trim().length < 2 ? ' is-invalid' : ''}`}>
                <span>Full Name</span>
                <input
                  type="text"
                  name="fullName"
                  value={form.fullName}
                  onChange={handleFormChange}
                  placeholder="Presales Engineer Test"
                  required
                  minLength={2}
                  autoComplete="name"
                />
              </label>

              <label className={`user-form-field form-field${form.email.trim().length > 0 && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim()) ? ' is-invalid' : ''}`}>
                <span>Email</span>
                <input
                  type="email"
                  name="email"
                  value={form.email}
                  onChange={handleFormChange}
                  placeholder="engineer@prologic.com"
                  required
                  autoComplete="email"
                />
              </label>

              <label className={`user-form-field form-field${form.password.length > 0 && form.password.length < 8 ? ' is-invalid' : ''}`}>
                <span>Password</span>
                <input
                  type="password"
                  name="password"
                  value={form.password}
                  onChange={handleFormChange}
                  placeholder="Minimum 8 characters"
                  required
                  minLength={8}
                  autoComplete="new-password"
                />
              </label>

              <label className="user-form-field">
                <span>Role</span>
                <select name="role" value={form.role} onChange={handleFormChange} required>
                  <option value="PRESALES_ENGINEER">Presales Engineer</option>
                  <option value="ADMIN">Administrator</option>
                </select>
              </label>

              {formError && (
                <p className="user-management-error" role="alert">
                  {formError}
                </p>
              )}

              <div className="user-modal-footer">
                <button
                  type="button"
                  className="btn-secondary btn-sm"
                  onClick={closeCreateModal}
                  disabled={creating}
                >
                  Cancel
                </button>
                <button type="submit" className="btn-primary btn-sm" disabled={creating || !isFormValid}>
                  {creating ? 'Creating…' : 'Create User'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete user"
        message={deleteTarget ? `Delete user ${deleteTarget.email}? This action cannot be undone.` : ''}
        confirmLabel="Delete"
        danger
        loading={deleting}
        onConfirm={confirmDeleteUser}
        onCancel={() => {
          if (!deleting) setDeleteTarget(null)
        }}
      />
    </section>
  )
}
