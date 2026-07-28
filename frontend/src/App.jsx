import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import prologicLogo from './assets/logo-prologic.png'
import ActivityLog from './components/ActivityLog'
import Dashboard from './components/Dashboard'
import Login from './components/Login'
import PresalesValidation from './components/PresalesValidation'
import ProposalHistory from './components/ProposalHistory'
import ProposalWizard from './components/ProposalWizard'
import UserManagement from './components/UserManagement'
import ConfirmDialog from './components/ui/ConfirmDialog'
import LoadingSpinner from './components/ui/LoadingSpinner'
import {
  api,
  clearSessionExpiredMessage,
  fetchDashboard as fetchDashboardRequest,
  getSessionExpiredMessage,
  getStoredToken,
  logoutRequest,
  openProposalPdf,
  restoreSession,
  setUnauthorizedHandler,
  updateProposalStatus,
} from './services/api'
import { getAllowedStatusOptions, statusClass } from './utils/proposalStatus'
import './utils/proposalStatus.css'
import './App.css'

const GENERATION_STEPS = [
  { id: 'analyzing', label: 'Analyzing requirements...' },
  { id: 'generating', label: 'Generating proposal...' },
  { id: 'preparing_preview', label: 'Preparing preview...' },
]

const PREVIEW_SECTIONS = [
  { key: 'title', label: 'Title', icon: '📋', variant: 'meta' },
  { key: 'client', label: 'Client', icon: '🏢', variant: 'meta' },
  { key: 'executive_summary', label: 'Executive Summary', icon: '📊', variant: 'text' },
  { key: 'client_requirements', label: 'Client Requirements', icon: '✅', variant: 'text' },
  { key: 'objectives', label: 'Objectives', icon: '🎯', variant: 'text' },
  { key: 'proposed_solution', label: 'Proposed Solution', icon: '💡', variant: 'text' },
  { key: 'infrastructure_sizing_report', label: 'Infrastructure Sizing Report', icon: '📐', variant: 'sizing' },
  { key: 'recommended_hardware', label: 'Smart Bill of Materials', icon: '🖥', variant: 'hardware' },
  { key: 'engineering_notes', label: 'Engineering Notes', icon: '📝', variant: 'bullets' },
  { key: 'cost_estimation', label: 'Cost Estimation', icon: '💰', variant: 'cost' },
  { key: 'project_timeline', label: 'Timeline', icon: '📅', variant: 'timeline' },
  { key: 'conclusion', label: 'Conclusion', icon: '📝', variant: 'text' },
]

const QUICK_START_TEMPLATES = [
  {
    id: 'enterprise-network',
    title: 'Enterprise Network',
    icon: '🌐',
    description: `Client: Regional Banking Group — Tunis HQ + 8 branch offices

Project scope: Design and deploy a modern enterprise LAN/WAN architecture to replace aging switching and routing infrastructure. The client requires high availability, network segmentation by business function, centralized management, and secure connectivity between headquarters and branches.

Key requirements:
- Dual-core redundant architecture with 10 Gbps backbone
- VLAN segmentation (users, servers, management, guest Wi-Fi, VoIP)
- Next-generation firewall at perimeter and inter-site VPN
- 802.1X authentication and NAC integration with Active Directory
- Wireless coverage for offices and meeting rooms
- 99.9% uptime SLA with documented failover procedures

Deliverables: Technical proposal, network topology, hardware bill of materials, implementation plan, testing strategy, and 12-month support.`,
  },
  {
    id: 'cloud-infrastructure',
    title: 'Cloud Infrastructure',
    icon: '☁',
    description: `Client: Mid-size Manufacturing Company — Hybrid Cloud Migration

Project scope: Migrate critical business applications from on-premises servers to a hybrid cloud model combining private infrastructure and Microsoft Azure.`,
  },
  {
    id: 'cybersecurity',
    title: 'Cybersecurity',
    icon: '🛡',
    description: `Client: Insurance Company — Security Posture Enhancement

Project scope: Strengthen the client's cybersecurity posture through a layered defense strategy covering network security, endpoint protection, identity management, and security monitoring aligned with ISO 27001 best practices.`,
  },
  {
    id: 'sd-wan',
    title: 'SD-WAN',
    icon: '🔗',
    description: `Client: Retail Chain — 15 Store Locations + Central DC

Project scope: Implement SD-WAN to replace MPLS-dependent branch connectivity, improve application performance for cloud SaaS tools, and simplify WAN management with centralized orchestration.`,
  },
]

const SECTION_CONFIG = [
  { key: 'executive_summary', label: 'Executive Summary', variant: 'card' },
  { key: 'client_requirements', label: 'Client Requirements', variant: 'card' },
  { key: 'problem_analysis', label: 'Problem Analysis', variant: 'card' },
  { key: 'objectives', label: 'Objectives', variant: 'card' },
  { key: 'proposed_solution', label: 'Proposed Solution', variant: 'card' },
  { key: 'network_architecture', label: 'Network Architecture', variant: 'card' },
  { key: 'network_design', label: 'Network Architecture', variant: 'card' },
  { key: 'infrastructure_sizing_report', label: 'Infrastructure Sizing Report', variant: 'sizing' },
  { key: 'recommended_hardware', label: 'Smart Bill of Materials', variant: 'hardware' },
  { key: 'engineering_notes', label: 'Engineering Notes', variant: 'bullets' },
  { key: 'technical_recommendations', label: 'Technical Recommendations', variant: 'tech' },
  { key: 'software_stack', label: 'Software Stack', variant: 'tags' },
  { key: 'technology_stack', label: 'Software Stack', variant: 'tags' },
  { key: 'security_architecture', label: 'Security Architecture', variant: 'security' },
  { key: 'security', label: 'Security Architecture', variant: 'security' },
  { key: 'implementation_methodology', label: 'Implementation Methodology', variant: 'timeline' },
  { key: 'implementation_plan', label: 'Implementation Methodology', variant: 'timeline' },
  { key: 'project_timeline', label: 'Project Timeline', variant: 'phases' },
  { key: 'risks', label: 'Risks', variant: 'warning' },
  { key: 'cost_estimation', label: 'Cost Estimation', variant: 'cost' },
  { key: 'cost_estimation_tnd', label: 'Cost Estimation', variant: 'cost' },
  { key: 'conclusion', label: 'Conclusion', variant: 'card' },
]

const pageTransition = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: { duration: 0.45, ease: 'easeOut' } },
}

const slideTransition = {
  initial: { opacity: 0, y: 24 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.4, ease: [0.22, 1, 0.36, 1] } },
  exit: { opacity: 0, y: -16, transition: { duration: 0.25 } },
}

const sidebarItemTransition = {
  initial: { opacity: 0, x: -16 },
  animate: (index) => ({
    opacity: 1,
    x: 0,
    transition: { delay: index * 0.05, duration: 0.35, ease: 'easeOut' },
  }),
}

const cardStagger = {
  initial: { opacity: 0, y: 16 },
  animate: (index) => ({
    opacity: 1,
    y: 0,
    transition: { delay: index * 0.06, duration: 0.35, ease: 'easeOut' },
  }),
}

function formatDate(value) {
  if (!value) return 'Unknown date'
  return new Date(value).toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function normalizeProposalList(payload) {
  if (Array.isArray(payload)) return payload
  if (Array.isArray(payload?.proposals) && payload.proposals.length > 0) return payload.proposals
  if (Array.isArray(payload?.data)) return payload.data
  return []
}

function formatLabel(key) {
  return String(key)
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase())
}

function toItems(value) {
  if (value === null || value === undefined || value === '') return []
  if (Array.isArray(value)) {
    if (value.length > 0 && typeof value[0] === 'object' && value[0] !== null) {
      return value
    }
    return value.map(String)
  }
  if (typeof value === 'object') {
    return Object.entries(value).map(([key, val]) => `${formatLabel(key)}: ${val}`)
  }
  return [String(value)]
}

function hasSectionValue(value) {
  if (value === null || value === undefined || value === '') return false
  if (Array.isArray(value)) return value.length > 0
  if (typeof value === 'object') return Object.keys(value).length > 0
  return true
}

function getProposalContent(record) {
  return record?.proposal || record?.generatedProposal || record || {}
}

function getHardwareRows(proposal) {
  const tech = proposal?.technical_recommendations
  if (Array.isArray(tech?.equipment) && tech.equipment.length > 0) {
    return tech.equipment.map((item) => ({
      category: item.category || 'Equipment',
      product: item.recommended_product || item.product || '',
      qty: item.qty || item.quantity || '1',
      confidence: item.confidence || '',
      justification: item.justification || item.rationale || '',
    }))
  }
  const hardware = proposal?.recommended_hardware
  if (Array.isArray(hardware) && hardware.length > 0) {
    return hardware.map((item) => ({
      category: item.category || 'Hardware',
      product: item.product || item.recommended_product || '',
      qty: item.qty || '1',
      confidence: item.confidence || '',
      justification: item.rationale || item.justification || '',
    }))
  }
  return []
}

function valueToEditableText(key, value) {
  if (value === null || value === undefined) return ''
  if (key === 'recommended_hardware' || key === 'hardware') {
    const rows = Array.isArray(value) && value[0]?.category !== undefined
      ? value
      : getHardwareRows({ recommended_hardware: value, technical_recommendations: { equipment: value } })
    return rows
      .map((row) => `${row.category}|${row.product}|${row.qty}|${row.confidence || ''}|${row.justification || row.rationale || ''}`)
      .join('\n')
  }
  if (key === 'project_timeline' && Array.isArray(value)) {
    return value
      .map((phase) => {
        if (typeof phase === 'object' && phase !== null) {
          return `${phase.phase || ''}|${phase.duration || ''}|${phase.activities || ''}`
        }
        return String(phase)
      })
      .join('\n')
  }
  if (key === 'cost_estimation' && typeof value === 'object' && !Array.isArray(value)) {
    return Object.entries(value).map(([k, v]) => `${k}: ${v}`).join('\n')
  }
  if (Array.isArray(value)) return value.map(String).join('\n')
  return String(value)
}

function editableTextToValue(key, text, originalValue) {
  const trimmed = text.trim()
  if (key === 'recommended_hardware') {
    if (!trimmed) return []
    return trimmed.split('\n').filter(Boolean).map((line) => {
      const parts = line.split('|')
      const [category = '', product = '', qty = '1', confidence = '', justification = ''] = parts
      return {
        category: category.trim(),
        product: product.trim(),
        qty: qty.trim() || '1',
        confidence: confidence.trim(),
        rationale: (parts.length > 4 ? parts.slice(4).join('|') : justification).trim(),
        justification: (parts.length > 4 ? parts.slice(4).join('|') : justification).trim(),
      }
    })
  }
  if (key === 'project_timeline') {
    if (!trimmed) return []
    return trimmed.split('\n').filter(Boolean).map((line) => {
      const [phase = '', duration = '', activities = ''] = line.split('|')
      return {
        phase: phase.trim() || 'Phase',
        duration: duration.trim(),
        activities: activities.trim(),
      }
    })
  }
  if (key === 'cost_estimation') {
    if (!trimmed) return {}
    const result = {}
    trimmed.split('\n').filter(Boolean).forEach((line) => {
      const colon = line.indexOf(':')
      if (colon === -1) return
      const k = line.slice(0, colon).trim()
      const v = line.slice(colon + 1).trim()
      if (k) result[k] = v
    })
    return Object.keys(result).length ? result : originalValue
  }
  if (Array.isArray(originalValue)) {
    return trimmed ? trimmed.split('\n').map((s) => s.trim()).filter(Boolean) : []
  }
  return trimmed
}

function truncateText(text, max = 220) {
  const cleaned = String(text || '').trim()
  if (cleaned.length <= max) return cleaned
  return `${cleaned.slice(0, max).trim()}…`
}

function detectInputHighlights(text) {
  const lower = text.toLowerCase()
  const tags = []
  if (/\b\d+\s*(users?|employees?)\b/.test(lower)) tags.push('User sizing detected')
  if (/\bbranch|site|office/i.test(lower)) tags.push('Multi-site scope')
  if (/\bfirewall|ngfw|fortigate/i.test(lower)) tags.push('Security / NGFW')
  if (/\bwifi|wireless|wi-fi/i.test(lower)) tags.push('Wireless')
  if (/\bvpn|sd-wan|mpls/i.test(lower)) tags.push('WAN / VPN')
  if (/\bcloud|azure|hybrid/i.test(lower)) tags.push('Cloud')
  return tags
}

function buildPreviewHighlights(proposalContent, inputValue) {
  if (!proposalContent || Object.keys(proposalContent).length < 2) {
    const words = inputValue.trim().split(/\s+/).filter(Boolean).length
    return {
      mode: 'draft',
      title: 'Proposal Preview',
      subtitle: words
        ? `${words} words — ready to generate`
        : 'Enter a project description to see live highlights',
      tags: detectInputHighlights(inputValue),
      summary: inputValue.trim()
        ? truncateText(inputValue, 280)
        : 'Describe client context, infrastructure goals, constraints, and expected deliverables.',
      meta: [],
    }
  }

  const tech = proposalContent.technical_recommendations
  const equipmentCount = Array.isArray(tech?.equipment) ? tech.equipment.length : 0
  const hardwareCount = Array.isArray(proposalContent.recommended_hardware)
    ? proposalContent.recommended_hardware.length
    : 0

  const meta = []
  if (proposalContent.project_classification) {
    meta.push({ label: 'Classification', value: proposalContent.project_classification })
  }
  if (proposalContent.sizing_confidence) {
    meta.push({ label: 'Sizing confidence', value: proposalContent.sizing_confidence })
  }
  if (proposalContent.client) {
    meta.push({ label: 'Client', value: proposalContent.client })
  }
  if (equipmentCount || hardwareCount) {
    meta.push({ label: 'Equipment lines', value: String(equipmentCount || hardwareCount) })
  }

  const cost = proposalContent.cost_estimation
  if (cost) {
    const costText =
      typeof cost === 'object'
        ? cost.total_estimated_tnd || cost.total || Object.values(cost).pop()
        : cost
    if (costText) meta.push({ label: 'Est. cost', value: String(costText) })
  }

  return {
    mode: 'proposal',
    title: proposalContent.title || 'Technical Proposal',
    subtitle: proposalContent.client ? `Prepared for ${proposalContent.client}` : 'Enterprise network proposal',
    tags: [
      proposalContent.preliminary_recommendations ? 'Preliminary recommendations' : null,
      proposalContent.sizing_confidence === 'LOW' ? 'Discovery required' : null,
    ].filter(Boolean),
    summary: truncateText(proposalContent.executive_summary, 320),
    meta,
  }
}

function SkeletonSidebar() {
  return (
    <div className="skeleton-group">
      {[1, 2, 3].map((i) => (
        <div key={i} className="skeleton-proposal-card">
          <div className="skeleton-line w-80" />
          <div className="skeleton-line w-50" />
          <div className="skeleton-line w-35" />
        </div>
      ))}
    </div>
  )
}

function SkeletonProposalView() {
  return (
    <div className="skeleton-view">
      <div className="skeleton-hero">
        <div className="skeleton-line w-25" />
        <div className="skeleton-line w-60" />
        <div className="skeleton-line w-40" />
      </div>
      <div className="skeleton-grid">
        {[1, 2, 3, 4, 5, 6].map((i) => (
          <div key={i} className="skeleton-section-card">
            <div className="skeleton-line w-35" />
            <div className="skeleton-line" />
            <div className="skeleton-line w-90" />
            <div className="skeleton-line w-70" />
          </div>
        ))}
      </div>
    </div>
  )
}

const TOAST_ICONS = {
  success: '✓',
  error: '!',
  warning: '⚠',
  info: 'ℹ',
}

function Toast({ message, type = 'success', onClose }) {
  useEffect(() => {
    const timer = setTimeout(onClose, 4500)
    return () => clearTimeout(timer)
  }, [onClose])

  return (
    <motion.div
      className={`toast toast-${type}`}
      initial={{ opacity: 0, y: 16, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 8, scale: 0.96 }}
      role="status"
    >
      <span className="toast-icon">{TOAST_ICONS[type] || 'ℹ'}</span>
      <span>{message}</span>
      <button type="button" className="toast-close" onClick={onClose} aria-label="Dismiss">
        ×
      </button>
    </motion.div>
  )
}

function DashboardHeader({ aiOnline, activeView, onNavigate, user, onLogout }) {
  return (
    <header className="enterprise-header saas-card">
      <div className="header-zone header-zone-left">
        <img
          src={prologicLogo}
          alt="Prologic Tunisia"
          className="logo"
        />
        <div className="brand-text">
          <span className="brand-name">Prologic Tunisia</span>
          <span className="brand-tagline">Enterprise Technical Proposal Generator</span>
        </div>
      </div>

      <div className="header-zone header-zone-center">
        <h1>Prologic AI Proposal Generator</h1>
        <p className="header-subtitle">
          Generate Enterprise Network Technical Proposals powered by Artificial Intelligence
        </p>
        <nav className="header-nav" aria-label="Main navigation">
          <button
            type="button"
            className={`header-nav-btn${activeView === 'dashboard' ? ' is-active' : ''}`}
            onClick={() => onNavigate('dashboard')}
          >
            Dashboard
          </button>
          <button
            type="button"
            className={`header-nav-btn${activeView === 'wizard' || activeView === 'compose' ? ' is-active' : ''}`}
            onClick={() => onNavigate('wizard')}
          >
            Generate
          </button>
          <button
            type="button"
            className={`header-nav-btn${activeView === 'history' ? ' is-active' : ''}`}
            onClick={() => onNavigate('history')}
          >
            📁 Proposal History
          </button>
          {user?.role === 'ADMIN' && (
            <button
              type="button"
              className={`header-nav-btn${activeView === 'users' ? ' is-active' : ''}`}
              onClick={() => onNavigate('users')}
            >
              Users
            </button>
          )}
          {user?.role === 'ADMIN' && (
            <button
              type="button"
              className={`header-nav-btn${activeView === 'activity' ? ' is-active' : ''}`}
              onClick={() => onNavigate('activity')}
            >
              Activity Log
            </button>
          )}
        </nav>
      </div>

      <div className="header-zone header-zone-right">
        {user && (
          <span className="header-user-chip">
            {user.fullName}
          </span>
        )}
        <span className="ai-badge">
          <span className="ai-badge-dot" />
          AI Powered
        </span>
        <span className={`status-badge${aiOnline ? ' is-online' : ''}`}>
          <span className="status-dot" />
          {aiOnline ? 'Backend Online' : 'Offline'}
        </span>
        {user && (
          <button type="button" className="btn-secondary btn-sm header-logout-btn" onClick={onLogout}>
            Logout
          </button>
        )}
      </div>
    </header>
  )
}

function StepProgress({ activeStep }) {
  if (!activeStep) return null
  const activeIndex = GENERATION_STEPS.findIndex((s) => s.id === activeStep)

  return (
    <div className="step-progress" role="status" aria-live="polite">
      {GENERATION_STEPS.map((step, index) => {
        const isComplete = index < activeIndex
        const isActive = step.id === activeStep
        return (
          <div
            key={step.id}
            className={`step-item${isComplete ? ' is-complete' : ''}${isActive ? ' is-active' : ''}`}
          >
            <span className="step-indicator">
              {isComplete ? '✓' : index + 1}
            </span>
            <span className="step-label">{step.label}</span>
          </div>
        )
      })}
    </div>
  )
}

function ErrorCard({ message, onDismiss }) {
  if (!message) return null
  return (
    <motion.div
      className="error-card"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      role="alert"
    >
      <div className="error-card-icon">!</div>
      <div className="error-card-body">
        <strong>Generation failed</strong>
        <p>{message}</p>
      </div>
      {onDismiss && (
        <button type="button" className="error-card-dismiss" onClick={onDismiss} aria-label="Dismiss error">
          ×
        </button>
      )}
    </motion.div>
  )
}

function LivePreviewPanel({ highlights }) {
  return (
    <aside className="live-preview saas-card">
      <div className="live-preview-header">
        <h3>Live Preview</h3>
        <span className={`preview-mode-badge mode-${highlights.mode}`}>
          {highlights.mode === 'proposal' ? 'Generated' : 'Draft'}
        </span>
      </div>

      <div className="preview-hero">
        <h4>{highlights.title}</h4>
        <p className="preview-subtitle">{highlights.subtitle}</p>
      </div>

      {highlights.meta.length > 0 && (
        <div className="preview-meta-grid">
          {highlights.meta.map((item) => (
            <div key={item.label} className="preview-meta-item">
              <span className="preview-meta-label">{item.label}</span>
              <span className="preview-meta-value">{item.value}</span>
            </div>
          ))}
        </div>
      )}

      {highlights.tags.length > 0 && (
        <div className="preview-tags">
          {highlights.tags.map((tag) => (
            <span key={tag} className="preview-tag">{tag}</span>
          ))}
        </div>
      )}

      <div className="preview-summary">
        <span className="preview-summary-label">Summary</span>
        <p>{highlights.summary}</p>
      </div>
    </aside>
  )
}

function QuickStartTemplates({ selectedTemplateId, onSelectTemplate, collapsed, onToggle }) {
  return (
    <section className="templates-section saas-card">
      <button type="button" className="templates-toggle" onClick={onToggle}>
        <div>
          <h2>Quick Start Templates</h2>
          <p>Pre-fill project descriptions for common enterprise scenarios</p>
        </div>
        <span className="templates-chevron">{collapsed ? '▼' : '▲'}</span>
      </button>

      {!collapsed && (
        <div className="templates-grid">
          {QUICK_START_TEMPLATES.map((template, index) => (
            <motion.button
              key={template.id}
              type="button"
              className={`template-card${selectedTemplateId === template.id ? ' is-selected' : ''}`}
              custom={index}
              variants={cardStagger}
              initial="initial"
              animate="animate"
              whileHover={{ y: -4, boxShadow: '0 8px 28px rgba(15, 76, 129, 0.14)' }}
              whileTap={{ scale: 0.98 }}
              onClick={() => onSelectTemplate(template)}
            >
              <span className="template-icon" aria-hidden="true">{template.icon}</span>
              <span className="template-title">{template.title}</span>
            </motion.button>
          ))}
        </div>
      )}
    </section>
  )
}

function SectionBlock({ label, variant, value, index }) {
  if (!hasSectionValue(value)) return null

  const content = (() => {
    if (variant === 'tech' && typeof value === 'object' && !Array.isArray(value)) {
      const equipment = value.equipment || []
      return (
        <div className="tech-preview">
          {equipment.slice(0, 4).map((item, rowIndex) => (
            <div key={rowIndex} className="tech-row">
              <span>{item.category}</span>
              <strong>{item.recommended_product}</strong>
              <em>×{item.qty || '1'}</em>
            </div>
          ))}
          {value.recommendation_rationale && (
            <p className="section-text">{truncateText(value.recommendation_rationale, 200)}</p>
          )}
        </div>
      )
    }

    if (variant === 'hardware' && Array.isArray(value)) {
      return (
        <div className="hardware-table">
          {value.map((item, rowIndex) => {
            if (typeof item !== 'object' || item === null) {
              return <p key={rowIndex} className="section-text">{String(item)}</p>
            }
            return (
              <div key={`${item.category}-${rowIndex}`} className="hardware-row">
                <span className="hardware-category">{item.category || 'Hardware'}</span>
                <strong className="hardware-product">{item.product}</strong>
                <p className="hardware-rationale">{item.rationale}</p>
              </div>
            )
          })}
        </div>
      )
    }

    if (variant === 'security' && typeof value === 'object' && !Array.isArray(value)) {
      return (
        <div className="security-grid">
          {Object.entries(value).map(([key, text]) => (
            <div key={key} className="security-item">
              <span className="security-label">{formatLabel(key)}</span>
              <p className="section-text">{String(text)}</p>
            </div>
          ))}
        </div>
      )
    }

    if (variant === 'phases' && Array.isArray(value)) {
      return (
        <div className="phase-table">
          {value.map((phase, phaseIndex) => {
            if (typeof phase === 'object' && phase !== null) {
              return (
                <div key={phase.phase || phaseIndex} className="phase-row">
                  <div className="phase-header">
                    <span className="timeline-step">{phaseIndex + 1}</span>
                    <strong>{phase.phase || `Phase ${phaseIndex + 1}`}</strong>
                    {phase.duration && <span className="phase-duration">{phase.duration}</span>}
                  </div>
                  {phase.activities && <p className="section-text">{phase.activities}</p>}
                </div>
              )
            }
            return (
              <div key={phase} className="phase-row">
                <span className="timeline-step">{phaseIndex + 1}</span>
                <span className="timeline-text">{String(phase)}</span>
              </div>
            )
          })}
        </div>
      )
    }

    const items = toItems(value)
    if (!items.length) return null

    if (variant === 'tags') {
      return (
        <div className="tag-list">
          {items.map((item) => (
            <motion.span key={item} className="tag-pill" whileHover={{ scale: 1.05 }}>
              {item}
            </motion.span>
          ))}
        </div>
      )
    }

    if (variant === 'timeline') {
      return (
        <ol className="timeline-list">
          {items.map((item, stepIndex) => (
            <li key={item}>
              <span className="timeline-step">{stepIndex + 1}</span>
              <span className="timeline-text">{item}</span>
            </li>
          ))}
        </ol>
      )
    }

    if (variant === 'bullets' || variant === 'warning') {
      return (
        <ul>
          {items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )
    }

    if (variant === 'cost') {
      if (typeof value === 'object' && !Array.isArray(value)) {
        return (
          <div className="cost-breakdown">
            {Object.entries(value).map(([key, amount]) => (
              <div key={key} className="cost-row">
                <span>{formatLabel(key)}</span>
                <strong>{String(amount)}</strong>
              </div>
            ))}
          </div>
        )
      }
      const display = typeof value === 'number' ? `${value.toLocaleString()} TND` : items[0]
      return <p className="cost-value">{display}</p>
    }

    if (items.length === 1) {
      return <p className="section-text">{items[0]}</p>
    }

    return (
      <ul className="section-text-list">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    )
  })()

  const variantClass =
    variant === 'tags' ? ' section-tags'
      : variant === 'timeline' ? ' section-timeline'
        : variant === 'phases' ? ' section-phases'
          : variant === 'hardware' ? ' section-hardware'
            : variant === 'tech' ? ' section-tech'
              : variant === 'security' ? ' section-security'
                : variant === 'cost' ? ' section-cost'
                  : variant === 'warning' ? ' section-warning'
                    : ''

  return (
    <motion.article
      className={`section-card saas-card${variantClass}`}
      custom={index}
      variants={cardStagger}
      initial="initial"
      animate="animate"
      whileHover={{ y: -2 }}
    >
      <h3>{label}</h3>
      {content}
    </motion.article>
  )
}

function EditablePreviewSection({ sectionKey, label, icon, variant, value, proposal, onSave }) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')

  function startEdit() {
    if (variant === 'hardware') {
      setDraft(valueToEditableText('recommended_hardware', getHardwareRows(proposal)))
    } else {
      setDraft(valueToEditableText(sectionKey, value))
    }
    setEditing(true)
  }

  function handleSave() {
    let updated
    if (variant === 'hardware') {
      const rows = editableTextToValue('recommended_hardware', draft, value)
      updated = { recommended_hardware: rows }
      if (proposal.technical_recommendations) {
        updated.technical_recommendations = {
          ...proposal.technical_recommendations,
          equipment: rows.map((row) => ({
            category: row.category,
            recommended_product: row.product,
            qty: row.qty,
            confidence: row.confidence,
            justification: row.justification || row.rationale,
          })),
        }
      }
    } else {
      updated = { [sectionKey]: editableTextToValue(sectionKey, draft, value) }
    }
    onSave(updated)
    setEditing(false)
  }

  function handleCancel() {
    setEditing(false)
    setDraft('')
  }

  const renderContent = () => {
    if (variant === 'hardware') {
      const rows = getHardwareRows(proposal)
      if (!rows.length) return <p className="preview-empty">No hardware recommendations yet.</p>
      return (
        <div className="enterprise-table-wrap">
          <table className="enterprise-table">
            <thead>
              <tr>
                <th>Category</th>
                <th>Product</th>
                <th>Est. Qty</th>
                <th>Confidence</th>
                <th>Engineering Justification</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={`${row.category}-${i}`}>
                  <td>{row.category}</td>
                  <td><strong>{row.product}</strong></td>
                  <td>{row.qty}</td>
                  <td>{row.confidence || '—'}</td>
                  <td>{row.justification}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
    }

    if (variant === 'sizing' && typeof value === 'object' && value !== null) {
      const labels = {
        employees: 'Employees',
        branches: 'Branches',
        estimated_network_ports: 'Estimated Network Ports',
        estimated_poe_ports: 'Estimated PoE Ports',
        estimated_access_switches: 'Estimated Access Switches',
        estimated_core_switches: 'Estimated Core Switches',
        estimated_wireless_aps: 'Estimated Wireless APs',
        estimated_ups: 'Estimated UPS',
        estimated_fiber_links: 'Estimated Fiber Links',
        estimated_network_devices: 'Estimated Network Devices',
        firewall_mode: 'Firewall Mode',
        internet_redundancy: 'Internet Redundancy',
        sizing_confidence: 'Sizing Confidence',
        project_complexity: 'Project Complexity',
      }
      const entries = Object.entries(labels)
        .map(([key, label]) => [label, value[key]])
        .filter(([, val]) => val !== undefined && val !== null && val !== '')
      if (!entries.length) return <p className="preview-empty">No sizing report available.</p>
      return (
        <div className="enterprise-table-wrap">
          <table className="enterprise-table sizing-report-table">
            <tbody>
              {entries.map(([label, val]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{String(val)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
    }

    if (variant === 'bullets') {
      const items = toItems(value)
      if (!items.length) return <p className="preview-empty">No engineering notes yet.</p>
      return (
        <ul className="section-text-list">
          {items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )
    }

    if (variant === 'timeline') {
      const phases = Array.isArray(value) ? value : []
      if (!phases.length) return <p className="preview-empty">No timeline defined.</p>
      return (
        <div className="vertical-timeline">
          {phases.map((phase, index) => {
            const isObject = typeof phase === 'object' && phase !== null
            return (
              <div key={index} className="vertical-timeline-card saas-card">
                <div className="vertical-timeline-marker">
                  <span className="timeline-step">{index + 1}</span>
                  {index < phases.length - 1 && <span className="vertical-timeline-line" />}
                </div>
                <div className="vertical-timeline-body">
                  <div className="vertical-timeline-header">
                    <strong>{isObject ? (phase.phase || `Phase ${index + 1}`) : String(phase)}</strong>
                    {isObject && phase.duration && (
                      <span className="phase-duration">{phase.duration}</span>
                    )}
                  </div>
                  {isObject && phase.activities && (
                    <p className="section-text">{phase.activities}</p>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )
    }

    if (variant === 'cost') {
      if (typeof value === 'object' && !Array.isArray(value)) {
        const entries = Object.entries(value)
        const totalKey = entries.find(([k]) => k.includes('total'))
        const lineItems = entries.filter(([k]) => !k.includes('total'))
        return (
          <div className="pricing-card">
            {lineItems.map(([key, amount]) => (
              <div key={key} className="pricing-row">
                <span>{formatLabel(key)}</span>
                <strong>{String(amount)}</strong>
              </div>
            ))}
            {totalKey && (
              <div className="pricing-total">
                <span>{formatLabel(totalKey[0])}</span>
                <strong>{String(totalKey[1])}</strong>
              </div>
            )}
          </div>
        )
      }
      return <p className="cost-value">{String(value)}</p>
    }

    if (variant === 'meta') {
      return <p className="preview-meta-value-lg">{String(value || '—')}</p>
    }

    const text = Array.isArray(value) ? value.join('\n') : String(value || '')
    return <p className="section-text preview-text-block">{text}</p>
  }

  const editHint = variant === 'hardware'
    ? 'Format: Category|Product|Qty|Confidence|Justification (one per line)'
    : variant === 'timeline'
      ? 'Format: Phase|Duration|Activities (one per line)'
      : variant === 'cost'
        ? 'Format: category: amount (one per line)'
        : 'Edit the section content below.'

  return (
    <motion.article
      className={`preview-section-card saas-card preview-variant-${variant}`}
      variants={cardStagger}
      initial="initial"
      animate="animate"
    >
      <div className="preview-section-header">
        <div className="preview-section-title">
          <span className="preview-section-icon" aria-hidden="true">{icon}</span>
          <h3>{label}</h3>
        </div>
        {!editing && (
          <button type="button" className="btn-edit-section" onClick={startEdit}>
            Edit
          </button>
        )}
      </div>

      {editing ? (
        <div className="preview-edit-mode">
          <p className="preview-edit-hint">{editHint}</p>
          <textarea
            className="preview-edit-textarea"
            rows={variant === 'hardware' || variant === 'timeline' ? 8 : 6}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <div className="preview-edit-actions">
            <button type="button" className="btn-primary btn-sm" onClick={handleSave}>Save</button>
            <button type="button" className="btn-secondary btn-sm" onClick={handleCancel}>Cancel</button>
          </div>
        </div>
      ) : (
        renderContent()
      )}
    </motion.article>
  )
}

function ProposalPreviewPage({
  proposal,
  proposalId,
  proposalStatus,
  allowedStatusTransitions,
  onStatusChange,
  statusUpdating,
  onUpdateProposal,
  onGeneratePdf,
  onBackToCompose,
  pdfLoading,
}) {
  const statusOptions = getAllowedStatusOptions(proposalStatus, allowedStatusTransitions)
  const getSectionValue = (key) => {
    if (key === 'recommended_hardware') {
      const rows = getHardwareRows(proposal)
      return rows.length ? rows : proposal.recommended_hardware
    }
    if (key === 'engineering_notes') {
      return proposal.engineering_notes
    }
    if (key === 'infrastructure_sizing_report') {
      return proposal.infrastructure_sizing_report
    }
    return proposal[key]
  }

  const showSection = (key, value) => {
    if (key === 'title' || key === 'client') return true
    if (key === 'recommended_hardware' || key === 'infrastructure_sizing_report' || key === 'engineering_notes') {
      return hasSectionValue(value)
    }
    return hasSectionValue(value)
  }

  const previewBlocks = useMemo(() => {
    const blocks = []
    let validationInserted = false

    PREVIEW_SECTIONS.forEach((section, index) => {
      const value = section.key === 'title' || section.key === 'client'
        ? proposal[section.key]
        : getSectionValue(section.key)

      if (section.key === 'client_requirements' && !validationInserted) {
        blocks.push({ type: 'validation', key: 'presales-validation' })
        validationInserted = true
      }

      if (!showSection(section.key, value)) return

      blocks.push({
        type: 'section',
        key: section.key,
        section,
        value,
        index,
      })

      if (section.key === 'executive_summary' && !validationInserted) {
        blocks.push({ type: 'validation', key: 'presales-validation' })
        validationInserted = true
      }
    })

    if (!validationInserted) {
      blocks.unshift({ type: 'validation', key: 'presales-validation' })
    }

    return blocks
  }, [proposal])

  return (
    <motion.div className="proposal-preview-page" {...slideTransition}>
      <div className="preview-page-hero saas-card">
        <div className="preview-page-hero-top">
          <div>
            <p className="proposal-hero-label">Proposal Preview</p>
            <h2>{proposal.title || 'Technical Proposal'}</h2>
            <p className="proposal-hero-meta">
              {proposal.client ? `Client: ${proposal.client}` : 'Review and edit before exporting PDF'}
            </p>
          </div>
          <button type="button" className="btn-secondary btn-sm" onClick={onBackToCompose}>
            ← Back to input
          </button>
        </div>
        {(proposal.project_classification || proposal.sizing_confidence || proposalStatus) && (
          <div className="proposal-badges">
            {proposalStatus && (
              <label className="proposal-status-control">
                <span className="proposal-status-label">Proposal Status</span>
                <select
                  className={`proposal-status-select ${statusClass(proposalStatus)}`}
                  value={proposalStatus}
                  disabled={!proposalId || statusUpdating || statusOptions.length <= 1}
                  onChange={(event) => onStatusChange?.(event.target.value)}
                  aria-label="Proposal status"
                >
                  {statusOptions.map((option) => (
                    <option key={option} value={option}>{option}</option>
                  ))}
                </select>
              </label>
            )}
            {proposal.project_classification && (
              <span className="proposal-badge">{proposal.project_classification}</span>
            )}
            {proposal.sizing_confidence && (
              <span className={`proposal-badge confidence-${String(proposal.sizing_confidence).toLowerCase()}`}>
                {proposal.sizing_confidence} confidence
              </span>
            )}
          </div>
        )}
      </div>

      <div className="preview-sections-stack">
        {previewBlocks.map((block) => {
          if (block.type === 'validation') {
            return <PresalesValidation key={block.key} proposal={proposal} />
          }
          const { section, value, index } = block
          return (
            <EditablePreviewSection
              key={section.key}
              sectionKey={section.key}
              label={section.label}
              icon={section.icon}
              variant={section.variant}
              value={value}
              proposal={proposal}
              onSave={onUpdateProposal}
              index={index}
            />
          )
        })}
      </div>

      <div className="preview-pdf-footer saas-card">
        <div className="preview-pdf-footer-text">
          <h3>Ready to export?</h3>
          <p>Review all sections above. Your edits will be included in the final PDF.</p>
        </div>
        <motion.button
          type="button"
          className="btn-primary btn-generate-pdf"
          disabled={pdfLoading}
          onClick={onGeneratePdf}
          whileHover={{ scale: pdfLoading ? 1 : 1.02 }}
          whileTap={{ scale: pdfLoading ? 1 : 0.98 }}
        >
          {pdfLoading ? (
            <>
              <span className="spinner" />
              Creating PDF…
            </>
          ) : (
            'Generate Final PDF'
          )}
        </motion.button>
      </div>
    </motion.div>
  )
}

function CreateWorkspace({
  inputValue,
  loading,
  generationStep,
  highlights,
  onChange,
  onGenerate,
}) {
  return (
    <section className="create-workspace saas-card">
      <div className="create-workspace-header">
        <div>
          <h2>New Proposal</h2>
          <p>Describe the client project — AI will produce a consulting-grade technical offer.</p>
        </div>
      </div>

      <StepProgress activeStep={generationStep} />

      <div className="create-panels">
        <div className="input-panel">
          <label htmlFor="project-description">Project description</label>
          <textarea
            id="project-description"
            rows={12}
            placeholder="Client: [Company Name]&#10;Scope: [Network upgrade / security / SD-WAN / datacenter]&#10;&#10;Describe users, branches, bandwidth, security requirements, redundancy, and expected deliverables..."
            value={inputValue}
            disabled={loading}
            onChange={onChange}
          />
          <div className="input-hint">
            Tip: Include employee count, branch sites, and bandwidth for accurate hardware sizing.
          </div>
        </div>

        <LivePreviewPanel highlights={highlights} />
      </div>

      <div className="work-actions">
        <motion.button
          type="button"
          className="btn-primary btn-generate"
          disabled={loading || !inputValue.trim()}
          onClick={onGenerate}
          whileHover={{ scale: loading ? 1 : 1.02 }}
          whileTap={{ scale: loading ? 1 : 0.98 }}
        >
          {loading ? (
            <>
              <span className="spinner" />
              Generating…
            </>
          ) : (
            'Generate Proposal'
          )}
        </motion.button>
      </div>
    </section>
  )
}

function ProposalView({ selectedProposal, proposalContent }) {
  const renderedLabels = new Set()
  let sectionIndex = 0

  return (
    <motion.div className="proposal-dashboard" {...slideTransition}>
      <div className="proposal-hero saas-card">
        <p className="proposal-hero-label">Proposal details</p>
        <h2>{selectedProposal.title || proposalContent.title || 'Technical Proposal'}</h2>
        <p className="proposal-hero-meta">
          {(selectedProposal.client || proposalContent.client) &&
            `Client: ${selectedProposal.client || proposalContent.client}`}
          {(selectedProposal.client || proposalContent.client) && selectedProposal.created_at && ' · '}
          {selectedProposal.created_at && formatDate(selectedProposal.created_at)}
        </p>
        {(proposalContent.project_classification || proposalContent.sizing_confidence) && (
          <div className="proposal-badges">
            {proposalContent.project_classification && (
              <span className="proposal-badge">{proposalContent.project_classification}</span>
            )}
            {proposalContent.sizing_confidence && (
              <span className={`proposal-badge confidence-${proposalContent.sizing_confidence.toLowerCase()}`}>
                {proposalContent.sizing_confidence} confidence
              </span>
            )}
          </div>
        )}
      </div>

      <div className="sections-grid">
        {SECTION_CONFIG.map(({ key, label, variant }) => {
          if (renderedLabels.has(label)) return null
          const value = proposalContent[key]
          if (!hasSectionValue(value)) return null
          renderedLabels.add(label)
          const idx = sectionIndex
          sectionIndex += 1
          return (
            <SectionBlock
              key={key}
              label={label}
              variant={variant}
              value={value}
              index={idx}
            />
          )
        })}
      </div>
    </motion.div>
  )
}

function App() {
  const [user, setUser] = useState(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [inputValue, setInputValue] = useState('')
  const [loading, setLoading] = useState(false)
  const [generationStep, setGenerationStep] = useState(null)
  const [error, setError] = useState('')
  const [proposals, setProposals] = useState([])
  const [selectedProposal, setSelectedProposal] = useState(null)
  const [historyLoading, setHistoryLoading] = useState(false)
  const [detailLoading, setDetailLoading] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedTemplateId, setSelectedTemplateId] = useState(null)
  const [templatesCollapsed, setTemplatesCollapsed] = useState(false)
  const [toast, setToast] = useState(null)
  const [confirmDialog, setConfirmDialog] = useState(null)
  const [confirmLoading, setConfirmLoading] = useState(false)
  const [aiOnline, setAiOnline] = useState(true)
  const [draftProposal, setDraftProposal] = useState(null)
  const [draftProposalId, setDraftProposalId] = useState(null)
  const [draftProposalStatus, setDraftProposalStatus] = useState('Draft')
  const [allowedStatusTransitions, setAllowedStatusTransitions] = useState(['Under Review'])
  const [statusUpdating, setStatusUpdating] = useState(false)
  const [showPreview, setShowPreview] = useState(false)
  const [pdfLoading, setPdfLoading] = useState(false)
  const [activeView, setActiveView] = useState('dashboard')
  const [historyScope, setHistoryScope] = useState('mine')
  const [dashboardData, setDashboardData] = useState(null)
  const [dashboardLoading, setDashboardLoading] = useState(false)
  const [authNotice, setAuthNotice] = useState('')

  useEffect(() => {
    setUnauthorizedHandler((message) => {
      setUser(null)
      setProposals([])
      setSelectedProposal(null)
      setDraftProposal(null)
      setShowPreview(false)
      setActiveView('dashboard')
      setAuthNotice(message || 'Your session expired, please log in again.')
    })

    async function bootstrapAuth() {
      const token = getStoredToken()
      if (!token) {
        setAuthLoading(false)
        return
      }

      try {
        const currentUser = await restoreSession()
        if (currentUser) {
          setUser(currentUser)
        } else {
          setUser(null)
        }
      } catch (error) {
        console.error('Auth bootstrap failed:', error)
        // Keep token on transient/network errors; only restoreSession clears on 401/expiry.
        setUser(null)
      } finally {
        setAuthLoading(false)
      }
    }

    bootstrapAuth()

    return () => {
      setUnauthorizedHandler(null)
    }
  }, [])

  async function handleLoginSuccess(loggedInUser) {
    setAuthNotice('')
    clearSessionExpiredMessage()
    setUser(loggedInUser)
    setActiveView('dashboard')
    await Promise.all([fetchProposals(), fetchDashboard()])
  }

  async function handleLogout() {
    await logoutRequest()
    setUser(null)
    setProposals([])
    setDashboardData(null)
    setSelectedProposal(null)
    setDraftProposal(null)
    setShowPreview(false)
    setActiveView('dashboard')
  }

  async function fetchDashboard() {
    setDashboardLoading(true)
    try {
      const data = await fetchDashboardRequest()
      setDashboardData(data)
    } catch (err) {
      console.error('Failed to load dashboard analytics:', err)
      setDashboardData(null)
    } finally {
      setDashboardLoading(false)
    }
  }

  async function fetchProposals(scope = historyScope) {
    setHistoryLoading(true)
    try {
      const params = {}
      if (user?.role === 'ADMIN' && scope === 'all') {
        params.scope = 'all'
      }
      const res = await api.get('/api/v1/proposals', { params })
      setProposals(normalizeProposalList(res.data))
    } catch (err) {
      console.error('Failed to fetch proposals', err)
      setProposals([])
    } finally {
      setHistoryLoading(false)
    }
  }

  function handleHistoryScopeChange(scope) {
    setHistoryScope(scope)
    fetchProposals(scope)
  }

  useEffect(() => {
    if (!authLoading && user) {
      fetchProposals()
      fetchDashboard()
    }
  }, [user, authLoading])

  useEffect(() => {
    async function checkHealth() {
      try {
        const res = await api.get('/api/v1/health')
        setAiOnline(res.data?.status === 'healthy')
      } catch {
        setAiOnline(false)
      }
    }
    checkHealth()
  }, [])

  const filteredProposals = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    if (!query) return proposals
    return proposals.filter((p) => {
      const title = (p.title || '').toLowerCase()
      const client = (p.client || '').toLowerCase()
      return title.includes(query) || client.includes(query)
    })
  }, [proposals, searchQuery])

  const proposalContent = getProposalContent(selectedProposal)
  const previewHighlights = useMemo(
    () => buildPreviewHighlights(
      selectedProposal && !detailLoading ? proposalContent : null,
      inputValue,
    ),
    [selectedProposal, detailLoading, proposalContent, inputValue],
  )

  function handleNavigate(view) {
    setActiveView(view)
    setError('')
    if (view === 'dashboard') {
      setShowPreview(false)
      setSelectedProposal(null)
      fetchDashboard()
    }
    if (view === 'wizard') {
      setShowPreview(false)
      setSelectedProposal(null)
    }
    if (view === 'compose') {
      setShowPreview(false)
    }
    if (view === 'history') {
      setShowPreview(false)
      setSelectedProposal(null)
      fetchProposals()
    }
  }

  function handleNewProposal() {
    setActiveView('wizard')
    setSelectedProposal(null)
    setInputValue('')
    setError('')
    setSelectedTemplateId(null)
    setDraftProposal(null)
    setDraftProposalId(null)
    setDraftProposalStatus('Draft')
    setAllowedStatusTransitions(['Under Review'])
    setShowPreview(false)
  }

  function handleWizardComplete(options = {}) {
    fetchProposals()
    fetchDashboard()
    if (options.goToHistory) {
      setActiveView('history')
    }
  }

  function handleSelectTemplate(template) {
    setInputValue(template.description)
    setSelectedTemplateId(template.id)
    setError('')
    setTemplatesCollapsed(true)
    document.getElementById('project-description')?.focus()
  }

  async function handleOpenFromHistory(proposalSummary) {
    setError('')
    setDetailLoading(true)
    try {
      const response = await api.get(`/api/v1/proposals/${proposalSummary.id}`)
      const detail = response.data
      const proposalData = detail.proposal || detail.generatedProposal
      if (!proposalData) {
        throw new Error('Saved proposal data is missing.')
      }
      setDraftProposal(proposalData)
      setDraftProposalId(detail.id)
      setDraftProposalStatus(detail.status || 'Draft')
      setAllowedStatusTransitions(
        detail.allowedStatusTransitions || detail.allowed_status_transitions || ['Under Review'],
      )
      setInputValue(detail.inputRequirements || '')
      setSelectedProposal(null)
      setShowPreview(true)
      setActiveView('compose')
    } catch (err) {
      console.error('Failed to open proposal preview:', err)
      setToast({ type: 'error', message: 'Could not open proposal preview.' })
    } finally {
      setDetailLoading(false)
    }
  }

  async function handleSelectProposal(proposalSummary) {
    setActiveView('compose')
    setShowPreview(false)
    setDraftProposal(null)
    setSelectedProposal(proposalSummary)
    setDetailLoading(true)
    setError('')
    try {
      const response = await api.get(`/api/v1/proposals/${proposalSummary.id}`)
      const detail = response.data
      setSelectedProposal(detail)
      if (detail.inputRequirements) {
        setInputValue(detail.inputRequirements)
      }
    } catch (err) {
      console.error('Failed to load proposal details:', err)
      setToast({ type: 'error', message: 'Could not load proposal details.' })
    } finally {
      setDetailLoading(false)
    }
  }

  function handleUpdateDraftProposal(updates) {
    setDraftProposal((prev) => ({ ...prev, ...updates }))
  }

  function handleBackToCompose() {
    setShowPreview(false)
  }

  function handleDeleteProposal(proposalSummary) {
    const label = proposalSummary.title || 'this proposal'
    setConfirmDialog({
      title: 'Delete proposal',
      message: `Delete "${label}"? This action cannot be undone.`,
      proposalSummary,
    })
  }

  async function confirmDeleteProposal() {
    const proposalSummary = confirmDialog?.proposalSummary
    if (!proposalSummary) return

    setConfirmLoading(true)
    try {
      await api.delete(`/api/v1/proposals/${proposalSummary.id}`)
      if (selectedProposal?.id === proposalSummary.id) {
        setSelectedProposal(null)
      }
      if (draftProposalId === proposalSummary.id) {
        setDraftProposalId(null)
      }
      await fetchProposals()
      await fetchDashboard()
      setToast({ type: 'success', message: 'Proposal deleted.' })
      setConfirmDialog(null)
    } catch (err) {
      console.error('Failed to delete proposal:', err)
      setToast({ type: 'error', message: 'Could not delete proposal.' })
    } finally {
      setConfirmLoading(false)
    }
  }

  async function generateProposal() {
    const documentText = inputValue.trim()
    if (!documentText || loading) return

    setLoading(true)
    setError('')
    setShowPreview(false)
    setGenerationStep('analyzing')

    try {
      await new Promise((r) => setTimeout(r, 500))
      setGenerationStep('generating')

      const proposalResponse = await api.post('/generate-proposal', {
        document_text: documentText,
      })

      if (!proposalResponse.data?.success || !proposalResponse.data?.proposal) {
        throw new Error(proposalResponse.data?.error || 'Failed to generate proposal')
      }

      setGenerationStep('preparing_preview')
      await new Promise((r) => setTimeout(r, 350))

      setDraftProposal(proposalResponse.data.proposal)
      setDraftProposalId(proposalResponse.data.id || null)
      setDraftProposalStatus('Draft')
      setAllowedStatusTransitions(['Under Review'])
      setShowPreview(true)
      setSelectedProposal(null)
      setActiveView('compose')

      await fetchProposals()
      await fetchDashboard()

      setToast({ type: 'success', message: 'Proposal generated and saved. Review the preview before exporting PDF.' })
    } catch (err) {
      console.error('Proposal generation failed:', err)
      const message =
        err.response?.data?.detail ||
        err.response?.data?.error?.message ||
        err.response?.data?.error ||
        err.message ||
        'Request failed. Ensure the backend is running.'
      setError(typeof message === 'string' ? message : 'Request failed.')
      setToast({ type: 'error', message: typeof message === 'string' ? message : 'Generation failed.' })
    } finally {
      setLoading(false)
      setGenerationStep(null)
    }
  }

  async function handleProposalStatusChange(nextStatus) {
    if (!draftProposalId || !nextStatus || nextStatus === draftProposalStatus) return

    setStatusUpdating(true)
    try {
      const result = await updateProposalStatus(draftProposalId, nextStatus)
      const updatedProposal = result?.proposal || {}
      const updatedStatus = updatedProposal.status || nextStatus
      setDraftProposalStatus(updatedStatus)
      setAllowedStatusTransitions(
        updatedProposal.allowedStatusTransitions
          || updatedProposal.allowed_status_transitions
          || [],
      )
      await fetchProposals(historyScope)
      await fetchDashboard()
      setToast({ type: 'success', message: `Proposal status updated to ${updatedStatus}.` })
    } catch (err) {
      const message = err.response?.data?.detail
        || err.response?.data?.error?.message
        || err.message
        || 'Failed to update proposal status.'
      setToast({ type: 'error', message })
    } finally {
      setStatusUpdating(false)
    }
  }

  async function exportFinalPdf() {
    if (!draftProposal || pdfLoading) return

    setPdfLoading(true)
    setError('')

    try {
      const pdfResponse = await api.post('/api/v1/proposals/export-pdf', {
        proposal: { ...draftProposal, status: draftProposalStatus },
        proposal_id: draftProposalId || undefined,
      })

      if (!pdfResponse.data?.success || !pdfResponse.data?.download_url) {
        throw new Error('Failed to export proposal PDF')
      }

      const proposalId = pdfResponse.data.proposal_id || draftProposalId
      if (!proposalId) {
        throw new Error('Proposal ID missing after PDF export.')
      }

      await openProposalPdf({
        proposalId,
        filename: `proposal_${proposalId}.pdf`,
      })

      await fetchProposals()

      if (proposalId) {
        setDraftProposalId(proposalId)
      }

      setToast({ type: 'success', message: 'PDF generated successfully. Download started.' })
    } catch (err) {
      console.error('PDF export failed:', err)
      const message =
        err.response?.data?.detail ||
        err.response?.data?.error?.message ||
        err.response?.data?.error ||
        err.message ||
        'PDF export failed.'
      setError(typeof message === 'string' ? message : 'PDF export failed.')
      setToast({ type: 'error', message: typeof message === 'string' ? message : 'PDF export failed.' })
    } finally {
      setPdfLoading(false)
    }
  }

  async function downloadStoredPdf(proposalId, event) {
    event?.stopPropagation()
    try {
      await openProposalPdf({
        proposalId,
        filename: `proposal_${proposalId}.pdf`,
      })
      setToast({ type: 'success', message: 'PDF opened in a new tab.' })
    } catch (err) {
      const message = err.message || 'Failed to open PDF.'
      setError(message)
      setToast({ type: 'error', message })
    }
  }

  if (authLoading) {
    return (
      <div className="auth-loading-screen">
        <LoadingSpinner size="lg" label="Loading Prologic Proposal Generator…" />
      </div>
    )
  }

  if (!user) {
    const notice = authNotice || getSessionExpiredMessage()
    return <Login onLoginSuccess={handleLoginSuccess} notice={notice} />
  }

  return (
    <motion.div className="saas-app" {...pageTransition}>
      <div className="dashboard-shell">
        <DashboardHeader
          aiOnline={aiOnline}
          activeView={activeView}
          onNavigate={handleNavigate}
          user={user}
          onLogout={handleLogout}
        />

        <div className="dashboard-body">
          <motion.aside
            className="saas-sidebar saas-card"
            initial={{ x: -20, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            transition={{ duration: 0.5, ease: 'easeOut' }}
          >
            <div className="sidebar-section-header">
              <h2>Previous Proposals</h2>
              <motion.button
                type="button"
                className="icon-button"
                onClick={fetchProposals}
                disabled={historyLoading}
                title="Refresh"
                whileHover={{ scale: 1.08 }}
                whileTap={{ scale: 0.94 }}
              >
                ↻
              </motion.button>
            </div>

            <motion.button
              type="button"
              className={`sidebar-nav-btn${activeView === 'history' ? ' is-active' : ''}`}
              onClick={() => handleNavigate('history')}
              whileHover={{ scale: 1.01 }}
              whileTap={{ scale: 0.99 }}
            >
              📁 Proposal History
            </motion.button>

            <motion.button
              type="button"
              className="btn-new-proposal"
              onClick={handleNewProposal}
              whileHover={{ scale: 1.02 }}
              whileTap={{ scale: 0.98 }}
            >
              + New Proposal
            </motion.button>

            <div className="sidebar-search">
              <input
                type="search"
                placeholder="Search proposals…"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                aria-label="Search proposals"
              />
            </div>

            <div className="sidebar-list">
              {historyLoading && <SkeletonSidebar />}

              {!historyLoading && filteredProposals.length === 0 && (
                <motion.div className="sidebar-empty" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                  {searchQuery
                    ? 'No proposals match your search.'
                    : 'No proposals yet. Generate your first AI proposal.'}
                </motion.div>
              )}

              {filteredProposals.map((p, index) => (
                <motion.div
                  key={p.id}
                  custom={index}
                  variants={sidebarItemTransition}
                  initial="initial"
                  animate="animate"
                  className={`proposal-card-wrap${selectedProposal?.id === p.id ? ' is-active' : ''}`}
                >
                  <button
                    type="button"
                    className="proposal-card"
                    onClick={() => handleSelectProposal(p)}
                  >
                    <span className="proposal-card-title">{p.title || 'Technical Proposal'}</span>
                    {p.client && <span className="proposal-card-client">{p.client}</span>}
                    <span className="proposal-card-date">{formatDate(p.created_at)}</span>
                    {(p.sizing_confidence || p.sizingConfidence) && (
                      <span className={`proposal-card-confidence confidence-${String(p.sizing_confidence || p.sizingConfidence).toLowerCase()}`}>
                        {p.sizing_confidence || p.sizingConfidence}
                      </span>
                    )}
                  </button>
                  {((user?.role === 'ADMIN') || ((p.engineerId || p.engineer_id || p.createdBy) === user?.id)) && (
                  <button
                    type="button"
                    className="proposal-delete-btn"
                    title="Delete proposal"
                    onClick={(e) => {
                      e.stopPropagation()
                      handleDeleteProposal(p)
                    }}
                  >
                    ×
                  </button>
                  )}
                  <button
                    type="button"
                    className="proposal-pdf-btn"
                    title="Download PDF"
                    onClick={(e) => downloadStoredPdf(p.id, e)}
                  >
                    PDF
                  </button>
                </motion.div>
              ))}
            </div>
          </motion.aside>

          <main className="saas-main">
            {!showPreview && activeView === 'compose' && (
              <QuickStartTemplates
                selectedTemplateId={selectedTemplateId}
                onSelectTemplate={handleSelectTemplate}
                collapsed={templatesCollapsed}
                onToggle={() => setTemplatesCollapsed((v) => !v)}
              />
            )}

            <ErrorCard message={error} onDismiss={() => setError('')} />

            <AnimatePresence mode="wait">
              {activeView === 'dashboard' ? (
                <Dashboard
                  key="dashboard"
                  user={user}
                  data={dashboardData}
                  loading={dashboardLoading}
                  onGenerate={() => handleNavigate('wizard')}
                  onHistory={() => handleNavigate('history')}
                  onOpenProposal={handleOpenFromHistory}
                  onManageUsers={() => handleNavigate('users')}
                  onViewActivityLog={() => handleNavigate('activity')}
                />
              ) : activeView === 'activity' ? (
                user?.role === 'ADMIN' ? (
                  <ActivityLog
                    key="activity"
                    onBack={() => handleNavigate('dashboard')}
                    onNotify={setToast}
                  />
                ) : (
                  <motion.div key="activity-forbidden" {...slideTransition} className="saas-card" style={{ padding: '2rem' }}>
                    <h2>Access Denied</h2>
                    <p>Only administrators can access the Activity Log.</p>
                  </motion.div>
                )
              ) : activeView === 'users' ? (
                <UserManagement
                  key="users"
                  currentUser={user}
                  onBack={() => handleNavigate('dashboard')}
                  onNotify={setToast}
                />
              ) : activeView === 'history' ? (
                <ProposalHistory
                  key="history"
                  proposals={proposals}
                  loading={historyLoading}
                  user={user}
                  historyScope={historyScope}
                  onScopeChange={handleHistoryScopeChange}
                  onRefresh={() => fetchProposals(historyScope)}
                  onOpen={handleOpenFromHistory}
                  onDownloadPdf={(item) => downloadStoredPdf(item.id)}
                  onDelete={handleDeleteProposal}
                  onNewProposal={handleNewProposal}
                />
              ) : activeView === 'wizard' ? (
                <ProposalWizard
                  key="wizard"
                  onComplete={handleWizardComplete}
                  onNotify={setToast}
                />
              ) : showPreview && draftProposal ? (
                <ProposalPreviewPage
                  key="preview"
                  proposal={draftProposal}
                  proposalId={draftProposalId}
                  proposalStatus={draftProposalStatus}
                  allowedStatusTransitions={allowedStatusTransitions}
                  onStatusChange={handleProposalStatusChange}
                  statusUpdating={statusUpdating}
                  onUpdateProposal={handleUpdateDraftProposal}
                  onGeneratePdf={exportFinalPdf}
                  onBackToCompose={handleBackToCompose}
                  pdfLoading={pdfLoading}
                />
              ) : activeView === 'compose' ? (
                <motion.div key="compose" {...slideTransition}>
                  <CreateWorkspace
                    inputValue={inputValue}
                    loading={loading}
                    generationStep={generationStep}
                    highlights={previewHighlights}
                    onChange={(e) => setInputValue(e.target.value)}
                    onGenerate={generateProposal}
                  />

                  {detailLoading && (
                    <div className="work-area saas-card">
                      <SkeletonProposalView />
                    </div>
                  )}

                  {!detailLoading && selectedProposal && (
                    <ProposalView
                      selectedProposal={selectedProposal}
                      proposalContent={proposalContent}
                    />
                  )}
                </motion.div>
              ) : null}
            </AnimatePresence>
          </main>
        </div>

        <footer className="enterprise-footer">
          <span>Prologic Tunisia © 2026</span>
          <span className="footer-divider">·</span>
          <span>AI Proposal Generator</span>
          <span className="footer-divider">·</span>
          <span>Enterprise Edition</span>
        </footer>
      </div>

      <AnimatePresence>
        {toast && (
          <Toast
            message={toast.message}
            type={toast.type}
            onClose={() => setToast(null)}
          />
        )}
      </AnimatePresence>

      <ConfirmDialog
        open={Boolean(confirmDialog)}
        title={confirmDialog?.title}
        message={confirmDialog?.message}
        confirmLabel="Delete"
        danger
        loading={confirmLoading}
        onConfirm={confirmDeleteProposal}
        onCancel={() => {
          if (!confirmLoading) setConfirmDialog(null)
        }}
      />
    </motion.div>
  )
}

export default App
