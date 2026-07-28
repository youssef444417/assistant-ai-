import { useMemo, useState } from 'react'
import { PROPOSAL_STATUSES, statusClass } from '../utils/proposalStatus'
import '../utils/proposalStatus.css'
import EmptyState from './ui/EmptyState'
import TableSkeleton from './ui/TableSkeleton'
import './ProposalHistory.css'

const STATUS_FILTER_OPTIONS = ['', ...PROPOSAL_STATUSES]
const SIZE_OPTIONS = ['', 'Small', 'Medium', 'Large', 'Unknown']

function formatHistoryDate(value) {
  if (!value) return '—'
  return new Date(value).toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function scoreClass(score) {
  if (score == null) return ''
  if (score >= 80) return 'score-high'
  if (score >= 60) return 'score-medium'
  return 'score-low'
}

function canDeleteProposal(item, currentUser) {
  if (!currentUser) return false
  if (currentUser.role === 'ADMIN') return true
  const ownerId = item.engineerId || item.engineer_id || item.createdBy
  return ownerId === currentUser.id
}

export default function ProposalHistory({
  proposals,
  loading,
  user,
  historyScope,
  onScopeChange,
  onRefresh,
  onOpen,
  onDownloadPdf,
  onDelete,
  onNewProposal,
}) {
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [sizeFilter, setSizeFilter] = useState('')
  const [dateFilter, setDateFilter] = useState('')

  const filteredProposals = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return proposals.filter((item) => {
      const title = String(item.title || '').toLowerCase()
      const client = String(item.clientName || item.client || '').toLowerCase()
      const status = item.status || 'Draft'
      const projectSize = item.projectSize || item.project_size || ''
      const createdAt = item.created_at || item.createdAt

      if (query && !title.includes(query) && !client.includes(query)) {
        return false
      }
      if (statusFilter && status !== statusFilter) {
        return false
      }
      if (sizeFilter && projectSize !== sizeFilter) {
        return false
      }
      if (dateFilter && createdAt) {
        const createdDate = new Date(createdAt).toISOString().slice(0, 10)
        if (createdDate !== dateFilter) {
          return false
        }
      }
      return true
    })
  }, [proposals, searchQuery, statusFilter, sizeFilter, dateFilter])

  const isAdmin = user?.role === 'ADMIN'

  return (
    <section className="proposal-history-page saas-card">
      <div className="proposal-history-header">
        <div>
          <p className="proposal-hero-label">Proposal History</p>
          <h2>Saved Proposals</h2>
          <p className="proposal-hero-meta">
            Every generated proposal is stored securely and remains available after refresh or logout.
          </p>
        </div>
        <div className="proposal-history-actions">
          {isAdmin && (
            <div className="history-scope-toggle" role="group" aria-label="Proposal scope">
              <button
                type="button"
                className={`scope-toggle-btn${historyScope === 'mine' ? ' is-active' : ''}`}
                onClick={() => onScopeChange('mine')}
              >
                My Proposals
              </button>
              <button
                type="button"
                className={`scope-toggle-btn${historyScope === 'all' ? ' is-active' : ''}`}
                onClick={() => onScopeChange('all')}
              >
                All Proposals
              </button>
            </div>
          )}
          <button type="button" className="btn-secondary btn-sm" onClick={onRefresh} disabled={loading}>
            ↻ Refresh
          </button>
          <button type="button" className="btn-primary btn-sm" onClick={onNewProposal}>
            + New Proposal
          </button>
        </div>
      </div>

      <div className="proposal-history-toolbar">
        <input
          type="search"
          className="history-search-input"
          placeholder="Search by client or title…"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          aria-label="Search proposals"
        />
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by status">
          {STATUS_FILTER_OPTIONS.map((option) => (
            <option key={option || 'all-status'} value={option}>
              {option || 'All statuses'}
            </option>
          ))}
        </select>
        <select value={sizeFilter} onChange={(e) => setSizeFilter(e.target.value)} aria-label="Filter by project size">
          {SIZE_OPTIONS.map((option) => (
            <option key={option || 'all-sizes'} value={option}>
              {option || 'All sizes'}
            </option>
          ))}
        </select>
        <input
          type="date"
          value={dateFilter}
          onChange={(e) => setDateFilter(e.target.value)}
          aria-label="Filter by date"
        />
      </div>

      {loading && <TableSkeleton rows={8} />}

      {!loading && proposals.length === 0 && (
        <EmptyState
          icon="📁"
          title="No proposals yet."
          message="Generated proposals will appear here permanently — ready to reopen, export, or manage at any time."
          action={(
            <button type="button" className="btn-primary btn-sm" onClick={onNewProposal}>
              Generate your first proposal
            </button>
          )}
        />
      )}

      {!loading && proposals.length > 0 && filteredProposals.length === 0 && (
        <div className="proposal-history-empty is-filtered">
          <p>No proposals match your current search or filters.</p>
          <button
            type="button"
            className="btn-secondary btn-sm"
            onClick={() => {
              setSearchQuery('')
              setStatusFilter('')
              setSizeFilter('')
              setDateFilter('')
            }}
          >
            Clear filters
          </button>
        </div>
      )}

      {!loading && filteredProposals.length > 0 && (
        <div className="proposal-history-table-wrap">
          <table className="proposal-history-table enterprise-table">
            <thead>
              <tr>
                <th>Title</th>
                <th>Client</th>
                <th>Date</th>
                <th>Status</th>
                <th>Score</th>
                <th>Readiness</th>
                <th>Size</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredProposals.map((item) => {
                const score = item.engineeringScore ?? item.engineering_score
                const projectSize = item.projectSize || item.project_size || '—'
                const readiness = item.readiness || '—'
                return (
                  <tr key={item.id}>
                    <td><strong>{item.title || 'Technical Proposal'}</strong></td>
                    <td>{item.clientName || item.client || '—'}</td>
                    <td>{formatHistoryDate(item.created_at || item.createdAt)}</td>
                    <td>
                      <span className={`proposal-status-badge ${statusClass(item.status)}`}>
                        {item.status || 'Draft'}
                      </span>
                    </td>
                    <td>
                      {score != null ? (
                        <span className={`proposal-score-badge ${scoreClass(score)}`}>{score}%</span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="readiness-cell">{readiness}</td>
                    <td>{projectSize}</td>
                    <td>
                      <div className="proposal-history-row-actions">
                        <button
                          type="button"
                          className="btn-primary btn-sm"
                          onClick={() => onOpen(item)}
                        >
                          Open
                        </button>
                        {item.has_pdf && (
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => onDownloadPdf(item)}
                          >
                            PDF
                          </button>
                        )}
                        {canDeleteProposal(item, user) && onDelete && (
                          <button
                            type="button"
                            className="btn-secondary btn-sm btn-danger-outline"
                            onClick={() => onDelete(item)}
                          >
                            Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
