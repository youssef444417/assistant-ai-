import { motion } from 'framer-motion'
import {
  actionClass,
  formatActionLabel,
} from '../utils/activityActions'
import '../components/ActivityLog.css'
import { statusClass } from '../utils/proposalStatus'
import '../utils/proposalStatus.css'
import EmptyState from './ui/EmptyState'
import './Dashboard.css'

function formatRole(role) {
  if (role === 'ADMIN') return 'Administrator'
  if (role === 'PRESALES_ENGINEER') return 'Presales Engineer'
  return role || 'User'
}

function formatDate(value) {
  if (!value) return '—'
  return new Date(value).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

function formatTime(value) {
  if (!value) return '—'
  return new Date(value).toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatScore(value) {
  if (value == null || Number.isNaN(Number(value))) return '0%'
  return `${Math.round(Number(value))}%`
}

function scoreClass(score) {
  if (score == null) return ''
  if (score >= 90) return 'score-high'
  if (score >= 70) return 'score-medium'
  return 'score-low'
}

function KpiSkeleton() {
  return (
    <div className="dashboard-kpi-card dashboard-skeleton-card">
      <div className="dashboard-skeleton-line dashboard-skeleton-icon" />
      <div className="dashboard-skeleton-line dashboard-skeleton-value" />
      <div className="dashboard-skeleton-line dashboard-skeleton-label" />
    </div>
  )
}

function TableSkeleton({ rows = 5 }) {
  return (
    <div className="dashboard-skeleton-table">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="dashboard-skeleton-row" />
      ))}
    </div>
  )
}

function getStatValue(stats, snakeKey, camelKey, fallback = 0) {
  if (stats == null) return fallback
  if (stats[camelKey] != null) return stats[camelKey]
  if (stats[snakeKey] != null) return stats[snakeKey]
  return fallback
}

const KPI_CONFIG = [
  { snake: 'total_proposals', camel: 'totalProposals', icon: '📄', label: 'Total Proposals', adminOnly: false },
  { snake: 'engineers', camel: 'engineers', icon: '👨‍💼', label: 'Presales Engineers', adminOnly: true },
  { snake: 'proposals_this_month', camel: 'proposalsThisMonth', icon: '📅', label: 'Proposals This Month', adminOnly: false },
  { snake: 'average_score', camel: 'averageScore', icon: '📊', label: 'Average Engineering Score', adminOnly: false, format: formatScore },
  { snake: 'ready_count', camel: 'readyCount', icon: '🎯', label: 'Ready for Commercial Offer', adminOnly: false },
  { snake: 'discovery_count', camel: 'discoveryCount', icon: '⚠', label: 'Client Discovery Required', adminOnly: false },
]

export default function Dashboard({
  user,
  data,
  loading,
  onGenerate,
  onHistory,
  onOpenProposal,
  onManageUsers,
  onViewActivityLog,
}) {
  const isAdmin = user?.role === 'ADMIN'
  const stats = data || {}
  const proposalStatus = stats.proposalStatus || stats.proposal_status || []
  const recentProposals = stats.recentProposals || stats.recent_proposals || []
  const recentActivity = stats.recentActivity || stats.recent_activity || []
  const topClients = stats.topClients || stats.top_clients || []
  const engineerPerformance = stats.engineerPerformance || stats.engineer_performance || []

  const visibleKpis = KPI_CONFIG.filter((item) => !item.adminOnly || isAdmin)

  return (
    <motion.section
      className="dashboard-page"
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <div className="dashboard-hero saas-card">
        <div>
          <p className="proposal-hero-label">Management Dashboard</p>
          <h2>Welcome, {user?.fullName || 'User'}</h2>
          <p className="dashboard-meta">
            <span className="dashboard-role-badge">{formatRole(user?.role)}</span>
            <span>{user?.email}</span>
          </p>
        </div>
      </div>

      <div className="dashboard-kpi-grid">
        {loading && visibleKpis.map((item) => <KpiSkeleton key={item.snake} />)}
        {!loading && visibleKpis.map((item) => {
          const rawValue = getStatValue(stats, item.snake, item.camel)
          const displayValue = item.format ? item.format(rawValue) : rawValue
          return (
            <motion.div
              key={item.snake}
              className="dashboard-kpi-card"
              whileHover={{ y: -3, boxShadow: '0 10px 24px rgba(15, 76, 129, 0.12)' }}
              transition={{ duration: 0.2 }}
            >
              <span className="dashboard-kpi-icon" aria-hidden="true">{item.icon}</span>
              <strong className="dashboard-kpi-value">{displayValue}</strong>
              <span className="dashboard-kpi-label">{item.label}</span>
            </motion.div>
          )
        })}
      </div>

      <div className="dashboard-actions saas-card">
        <h3>Quick Actions</h3>
        <div className="dashboard-action-buttons">
          <button type="button" className="btn-primary" onClick={onGenerate}>
            Generate Proposal
          </button>
          <button type="button" className="btn-secondary" onClick={onHistory}>
            Proposal History
          </button>
          {isAdmin && onManageUsers && (
            <button type="button" className="btn-secondary" onClick={onManageUsers}>
              Users
            </button>
          )}
          {isAdmin && onViewActivityLog && (
            <button type="button" className="btn-secondary" onClick={onViewActivityLog}>
              Activity Log
            </button>
          )}
        </div>
      </div>

      <div className="dashboard-grid-two">
        <div className="dashboard-panel saas-card">
          <div className="dashboard-recent-header">
            <h3>Proposal Status Analytics</h3>
          </div>
          {loading && <TableSkeleton rows={5} />}
          {!loading && proposalStatus.length === 0 && (
            <EmptyState icon="📊" title="No analytics available yet." />
          )}
          {!loading && proposalStatus.length > 0 && (
            <div className="dashboard-status-grid">
              {proposalStatus.map((item) => (
                <div key={item.status} className="dashboard-status-item">
                  <span className={`proposal-status-badge ${statusClass(item.status)}`}>
                    {item.status}
                  </span>
                  <div className="dashboard-status-metrics">
                    <strong>{item.count}</strong>
                    <span>{item.percentage}%</span>
                  </div>
                  <div className="dashboard-status-bar">
                    <div
                      className={`dashboard-status-bar-fill ${statusClass(item.status)}`}
                      style={{ width: `${Math.min(item.percentage, 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="dashboard-panel saas-card">
          <div className="dashboard-recent-header">
            <h3>Top Clients</h3>
          </div>
          {loading && <TableSkeleton rows={5} />}
          {!loading && topClients.length === 0 && (
            <EmptyState icon="🏢" title="No analytics available yet." message="Client rankings will appear after proposals are created." />
          )}
          {!loading && topClients.length > 0 && (
            <table className="enterprise-table dashboard-table">
              <thead>
                <tr>
                  <th>Client</th>
                  <th>Total Proposals</th>
                </tr>
              </thead>
              <tbody>
                {topClients.map((item) => (
                  <tr key={item.client}>
                    <td><strong>{item.client}</strong></td>
                    <td>{item.totalProposals ?? item.total_proposals ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <div className="dashboard-panel saas-card">
        <div className="dashboard-recent-header">
          <h3>Recent Proposals</h3>
        </div>
        {loading && <TableSkeleton rows={6} />}
        {!loading && recentProposals.length === 0 && (
          <EmptyState icon="📄" title="No proposals yet." message="Generate your first technical offer to see it here." />
        )}
        {!loading && recentProposals.length > 0 && (
          <div className="dashboard-table-wrap">
            <table className="enterprise-table dashboard-table">
              <thead>
                <tr>
                  <th>Client</th>
                  <th>Engineer</th>
                  <th>Status</th>
                  <th>Engineering Score</th>
                  <th>Date</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {recentProposals.map((item) => {
                  const score = item.engineeringScore ?? item.engineering_score
                  return (
                    <tr key={item.id}>
                      <td><strong>{item.clientName || item.client || '—'}</strong></td>
                      <td>{item.engineerName || item.engineer_name || '—'}</td>
                      <td>
                        <span className={`proposal-status-badge ${statusClass(item.status)}`}>
                          {item.status || 'Draft'}
                        </span>
                      </td>
                      <td>
                        {score != null ? (
                          <span className={`proposal-score-badge ${scoreClass(score)}`}>
                            {score}%
                          </span>
                        ) : '—'}
                      </td>
                      <td>{formatDate(item.createdAt || item.created_at)}</td>
                      <td>
                        <button
                          type="button"
                          className="btn-primary btn-sm"
                          onClick={() => onOpenProposal(item)}
                        >
                          Open
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="dashboard-grid-two">
        <div className="dashboard-panel saas-card">
          <div className="dashboard-recent-header">
            <h3>Recent Activity</h3>
            {isAdmin && onViewActivityLog && (
              <button type="button" className="btn-secondary btn-sm" onClick={onViewActivityLog}>
                View all
              </button>
            )}
          </div>
          {loading && <TableSkeleton rows={5} />}
          {!loading && recentActivity.length === 0 && (
            <EmptyState icon="📋" title="No activity recorded." />
          )}
          {!loading && recentActivity.length > 0 && (
            <div className="dashboard-activity-feed">
              {recentActivity.map((item) => (
                <div key={item.id} className="dashboard-activity-feed-item">
                  <span className="dashboard-activity-time">{formatTime(item.timestamp)}</span>
                  <div>
                    <span className={`activity-action-badge ${actionClass(item.action)}`}>
                      {formatActionLabel(item.action)}
                    </span>
                    <p>{item.description}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {isAdmin && (
          <div className="dashboard-panel saas-card">
            <div className="dashboard-recent-header">
              <h3>Engineer Performance</h3>
            </div>
            {loading && <TableSkeleton rows={5} />}
            {!loading && engineerPerformance.length === 0 && (
              <EmptyState icon="👨‍💼" title="No analytics available yet." message="Engineer metrics will populate as proposals are generated." />
            )}
            {!loading && engineerPerformance.length > 0 && (
              <div className="dashboard-table-wrap">
                <table className="enterprise-table dashboard-table">
                  <thead>
                    <tr>
                      <th>Engineer</th>
                      <th>Generated</th>
                      <th>Avg Score</th>
                      <th>Approved</th>
                    </tr>
                  </thead>
                  <tbody>
                    {engineerPerformance.map((item) => (
                      <tr key={item.engineerId || item.engineer_id || item.engineerName}>
                        <td><strong>{item.engineerName || item.engineer_name}</strong></td>
                        <td>{item.generatedProposals ?? item.generated_proposals ?? 0}</td>
                        <td>{formatScore(item.averageScore ?? item.average_score)}</td>
                        <td>{item.approvedProposals ?? item.approved_proposals ?? 0}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </motion.section>
  )
}
