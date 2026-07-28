import { useCallback, useEffect, useState } from 'react'
import {
  fetchActivityLog,
  fetchUsers,
  getApiErrorMessage,
} from '../services/api'
import {
  ACTIVITY_ACTIONS,
  actionClass,
  formatActionLabel,
  formatActivityDate,
  formatEntityLabel,
  formatRole,
} from '../utils/activityActions'
import EmptyState from './ui/EmptyState'
import TableSkeleton from './ui/TableSkeleton'
import './ActivityLog.css'

const PAGE_SIZE = 20

function ActivityDetailModal({ item, onClose }) {
  if (!item) return null

  return (
    <div className="activity-detail-modal-backdrop" onClick={onClose}>
      <div
        className="activity-detail-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="activity-detail-title"
        onClick={(event) => event.stopPropagation()}
      >
        <h3 id="activity-detail-title">Activity Details</h3>
        <div className="activity-detail-grid">
          <div className="activity-detail-item">
            <span>Timestamp</span>
            <strong>{formatActivityDate(item.timestamp)}</strong>
          </div>
          <div className="activity-detail-item">
            <span>Username</span>
            <strong>{item.username}</strong>
          </div>
          <div className="activity-detail-item">
            <span>Role</span>
            <strong>{formatRole(item.role)}</strong>
          </div>
          <div className="activity-detail-item">
            <span>Action</span>
            <span className={`activity-action-badge ${actionClass(item.action)}`}>
              {formatActionLabel(item.action)}
            </span>
          </div>
          <div className="activity-detail-item">
            <span>Description</span>
            <strong>{item.description}</strong>
          </div>
          <div className="activity-detail-item">
            <span>Entity</span>
            <strong>{formatEntityLabel(item)}</strong>
          </div>
          {item.ipAddress || item.ip_address ? (
            <div className="activity-detail-item">
              <span>IP Address</span>
              <strong>{item.ipAddress || item.ip_address}</strong>
            </div>
          ) : null}
          {item.metadata ? (
            <div className="activity-detail-item">
              <span>Metadata</span>
              <pre className="activity-detail-metadata">
                {JSON.stringify(item.metadata, null, 2)}
              </pre>
            </div>
          ) : null}
        </div>
        <div style={{ marginTop: '1rem' }}>
          <button type="button" className="btn-secondary btn-sm" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  )
}

export default function ActivityLog({ onBack, onNotify }) {
  const [items, setItems] = useState([])
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [total, setTotal] = useState(0)
  const [search, setSearch] = useState('')
  const [actionFilter, setActionFilter] = useState('')
  const [dateFilter, setDateFilter] = useState('')
  const [userFilter, setUserFilter] = useState('')
  const [selectedItem, setSelectedItem] = useState(null)

  const loadActivity = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const result = await fetchActivityLog({
        page,
        pageSize: PAGE_SIZE,
        search: search.trim() || undefined,
        action: actionFilter || undefined,
        date: dateFilter || undefined,
        userId: userFilter || undefined,
      })
      setItems(result.data || [])
      setTotal(result.total || 0)
      setTotalPages(result.totalPages || result.total_pages || 1)
    } catch (err) {
      const message = getApiErrorMessage(err, 'Failed to load activity log.')
      setError(message)
      if (onNotify) onNotify({ type: 'error', message })
    } finally {
      setLoading(false)
    }
  }, [page, search, actionFilter, dateFilter, userFilter, onNotify])

  useEffect(() => {
    loadActivity()
  }, [loadActivity])

  useEffect(() => {
    async function loadUsers() {
      try {
        const data = await fetchUsers()
        setUsers(data)
      } catch {
        setUsers([])
      }
    }
    loadUsers()
  }, [])

  function handleSearchSubmit(event) {
    event.preventDefault()
    setPage(1)
    loadActivity()
  }

  return (
    <section className="activity-log-page saas-card">
      <div className="proposal-history-header">
        <div>
          <p className="proposal-hero-label">Administration</p>
          <h2>Activity Log</h2>
          <p className="proposal-hero-meta">
            Complete audit trail of authentication, administration, proposal, workflow, and PDF actions.
          </p>
        </div>
        <div className="proposal-history-actions">
          <button type="button" className="btn-secondary btn-sm" onClick={onBack}>
            ← Back
          </button>
          <button type="button" className="btn-secondary btn-sm" onClick={loadActivity} disabled={loading}>
            ↻ Refresh
          </button>
        </div>
      </div>

      <form className="activity-log-toolbar" onSubmit={handleSearchSubmit}>
        <input
          type="search"
          className="activity-log-search"
          placeholder="Search user, action, description…"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          aria-label="Search activity log"
        />
        <select
          value={userFilter}
          onChange={(event) => {
            setUserFilter(event.target.value)
            setPage(1)
          }}
          aria-label="Filter by user"
        >
          <option value="">All users</option>
          {users.map((user) => (
            <option key={user.id} value={user.id}>
              {user.fullName}
            </option>
          ))}
        </select>
        <select
          value={actionFilter}
          onChange={(event) => {
            setActionFilter(event.target.value)
            setPage(1)
          }}
          aria-label="Filter by action"
        >
          {ACTIVITY_ACTIONS.map((option) => (
            <option key={option || 'all-actions'} value={option}>
              {formatActionLabel(option)}
            </option>
          ))}
        </select>
        <input
          type="date"
          value={dateFilter}
          onChange={(event) => {
            setDateFilter(event.target.value)
            setPage(1)
          }}
          aria-label="Filter by date"
        />
        <button type="submit" className="btn-primary btn-sm">Search</button>
      </form>

      {loading && <TableSkeleton rows={8} />}
      {error && !loading && <div className="proposal-history-empty is-filtered"><p>{error}</p></div>}

      {!loading && !error && items.length === 0 && (
        <EmptyState
          icon="📋"
          title="No activity recorded."
          message="Authentication, proposal, workflow, and PDF actions will appear here as they occur."
        />
      )}

      {!loading && !error && items.length > 0 && (
        <>
          <div className="activity-log-table-wrap">
            <table className="enterprise-table activity-log-table">
              <thead>
                <tr>
                  <th>Date &amp; Time</th>
                  <th>User</th>
                  <th>Role</th>
                  <th>Action</th>
                  <th>Description</th>
                  <th>Entity</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr
                    key={item.id}
                    className="activity-log-row"
                    onClick={() => setSelectedItem(item)}
                  >
                    <td>{formatActivityDate(item.timestamp)}</td>
                    <td><strong>{item.username}</strong></td>
                    <td>{formatRole(item.role)}</td>
                    <td>
                      <span className={`activity-action-badge ${actionClass(item.action)}`}>
                        {formatActionLabel(item.action)}
                      </span>
                    </td>
                    <td>{item.description}</td>
                    <td>{formatEntityLabel(item)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="activity-log-pagination">
            <span>
              Page {page} of {totalPages} · {total} total entries
            </span>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <button
                type="button"
                className="btn-secondary btn-sm"
                disabled={page <= 1}
                onClick={() => setPage((value) => Math.max(1, value - 1))}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn-secondary btn-sm"
                disabled={page >= totalPages}
                onClick={() => setPage((value) => value + 1)}
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}

      <ActivityDetailModal item={selectedItem} onClose={() => setSelectedItem(null)} />
    </section>
  )
}
