import { motion } from 'framer-motion'
import { useMemo, useRef, useState } from 'react'
import {
  buildDocumentTextForGeneration,
  buildDraftProposalForValidation,
  exportProposalPdf,
  generateProposal,
  getProposalDocxUrl,
  openProposalDocx,
  openProposalPdf,
  readLocalTextFile,
  uploadCahierDesCharges,
} from '../services/proposalApi'
import LoadingSpinner from './ui/LoadingSpinner'
import PresalesValidation from './PresalesValidation'
import './ProposalWizard.css'

const WIZARD_STEPS = [
  { id: 1, label: 'Upload cahier des charges' },
  { id: 2, label: 'Review missing information' },
  { id: 3, label: 'Preview project scope' },
  { id: 4, label: 'Generate & export' },
]

const EMPTY_TEAM_MEMBER = { name: '', email: '', phone: '' }

function createTeamMemberRow() {
  return { ...EMPTY_TEAM_MEMBER }
}

function normalizeTeamMembers(rows) {
  return rows
    .map((row) => ({
      name: String(row.name || '').trim(),
      email: String(row.email || '').trim(),
      phone: String(row.phone || '').trim(),
    }))
    .filter((row) => row.name)
}

function StepIndicator({ currentStep }) {
  return (
    <nav className="wizard-step-indicator" aria-label={`Step ${currentStep} of ${WIZARD_STEPS.length}`}>
      <ol className="wizard-step-list">
        {WIZARD_STEPS.map((step) => {
          const status =
            step.id < currentStep ? 'is-complete' : step.id === currentStep ? 'is-active' : 'is-upcoming'
          return (
            <li
              key={step.id}
              className={`wizard-step-item ${status}`}
              aria-current={step.id === currentStep ? 'step' : undefined}
            >
              <span className="wizard-step-marker" aria-hidden="true">
                {step.id < currentStep ? '✓' : step.id}
              </span>
              <span className="wizard-step-label">{step.label}</span>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

function UploadStep({
  uploadMeta,
  uploadLoading,
  uploadError,
  selectedFileName,
  onFileSelect,
}) {
  const inputRef = useRef(null)
  const [dragOver, setDragOver] = useState(false)

  function handleFiles(files) {
    const file = files?.[0]
    if (file) onFileSelect(file)
  }

  return (
    <div className="wizard-panel saas-card">
      <h3>Upload cahier des charges</h3>
      <p className="wizard-panel-desc">
        Upload the client specification document (PDF, DOCX, or TXT). Text will be extracted on the server.
      </p>

      <div
        className={`wizard-upload-zone${dragOver ? ' is-dragover' : ''}${selectedFileName ? ' has-file' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setDragOver(true)
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragOver(false)
          handleFiles(e.dataTransfer.files)
        }}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            inputRef.current?.click()
          }
        }}
        role="button"
        tabIndex={0}
        aria-label="Upload cahier des charges file"
      >
        <input
          ref={inputRef}
          type="file"
          className="wizard-upload-input"
          accept=".pdf,.docx,.doc,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
          onChange={(e) => handleFiles(e.target.files)}
        />
        <span className="wizard-upload-icon" aria-hidden="true">📄</span>
        <span className="wizard-upload-label">
          {selectedFileName ? selectedFileName : 'Choose file or drag and drop'}
        </span>
        <span className="wizard-upload-hint">
          Supported formats: PDF, DOCX, TXT. Extraction runs automatically after upload.
        </span>
      </div>

      {uploadLoading && (
        <div className="wizard-loading-block">
          <LoadingSpinner size="lg" label="Extracting document text…" />
        </div>
      )}

      {uploadMeta && !uploadLoading && (
        <div className="wizard-upload-meta">
          <strong>{uploadMeta.original_filename || uploadMeta.originalFilename}</strong>
          <span>
            {uploadMeta.char_count ?? uploadMeta.charCount} characters ·{' '}
            {uploadMeta.word_count ?? uploadMeta.wordCount} words ·{' '}
            {(uploadMeta.file_type || uploadMeta.fileType || '').toUpperCase()}
          </span>
        </div>
      )}

      {uploadError && <p className="wizard-error" style={{ marginTop: '1rem' }}>{uploadError}</p>}
    </div>
  )
}

function ReviewStep({
  draftProposal,
  proposedSolutionSummary,
  onProposedSolutionChange,
  teamMembers,
  onTeamMemberChange,
  onAddTeamMember,
  onRemoveTeamMember,
}) {
  return (
    <>
      <div className="wizard-panel saas-card">
        <h3>Engineer inputs</h3>
        <p className="wizard-panel-desc">
          Complete the proposed solution summary and dedicated team for the DOCX export.
        </p>

        <div className="wizard-engineer-fields">
          <div className="wizard-field">
            <label htmlFor="proposed-solution-summary">Proposed solution summary</label>
            <textarea
              id="proposed-solution-summary"
              rows={5}
              placeholder="Summarize the recommended technical approach, key components, and delivery model…"
              value={proposedSolutionSummary}
              onChange={(e) => onProposedSolutionChange(e.target.value)}
            />
          </div>

          <div className="wizard-team-section">
            <h4>Équipe dédiée</h4>
            {teamMembers.map((member, index) => (
              <div key={index} className="wizard-team-row">
                <div className="wizard-field">
                  <label htmlFor={`team-name-${index}`}>Name</label>
                  <input
                    id={`team-name-${index}`}
                    type="text"
                    placeholder="Full name"
                    value={member.name}
                    onChange={(e) => onTeamMemberChange(index, 'name', e.target.value)}
                  />
                </div>
                <div className="wizard-field">
                  <label htmlFor={`team-email-${index}`}>Email</label>
                  <input
                    id={`team-email-${index}`}
                    type="email"
                    placeholder="email@prologic.tn"
                    value={member.email}
                    onChange={(e) => onTeamMemberChange(index, 'email', e.target.value)}
                  />
                </div>
                <div className="wizard-field">
                  <label htmlFor={`team-phone-${index}`}>Phone</label>
                  <input
                    id={`team-phone-${index}`}
                    type="tel"
                    placeholder="+216 …"
                    value={member.phone}
                    onChange={(e) => onTeamMemberChange(index, 'phone', e.target.value)}
                  />
                </div>
                <button
                  type="button"
                  className="wizard-team-remove btn-danger-outline"
                  onClick={() => onRemoveTeamMember(index)}
                  disabled={teamMembers.length <= 1}
                  aria-label={`Remove team member ${index + 1}`}
                >
                  Remove
                </button>
              </div>
            ))}
            <button type="button" className="btn-secondary btn-sm" onClick={onAddTeamMember}>
              + Add team member
            </button>
          </div>
        </div>
      </div>

      <PresalesValidation proposal={draftProposal} />
    </>
  )
}

function PreviewStep({
  projectScope,
  onProjectScopeChange,
  teamMembers,
  regenerating,
  onRegenerate,
  generationError,
  onRetryGeneration,
}) {
  const validTeam = normalizeTeamMembers(teamMembers)

  if (generationError) {
    return (
      <div className="wizard-panel saas-card wizard-generation-error">
        <h3>Generation failed</h3>
        <p className="wizard-panel-desc">{generationError}</p>
        <button
          type="button"
          className="btn-primary btn-sm"
          onClick={onRetryGeneration}
          disabled={regenerating}
        >
          {regenerating ? (
            <>
              <span className="spinner" />
              Retrying…
            </>
          ) : (
            'Retry'
          )}
        </button>
      </div>
    )
  }

  return (
    <div className="wizard-panel saas-card">
      <h3>Scoop du projet</h3>
      <p className="wizard-panel-desc">
        Review and edit the AI-generated project scope before export. Use Regenerate to request a new version.
      </p>

      <div className="ai-editable-field">
        <span className="ai-editable-badge">AI-generated · editable</span>
        <textarea
          className="wizard-scope-textarea ai-editable-content"
          rows={14}
          value={projectScope}
          onChange={(e) => onProjectScopeChange(e.target.value)}
          placeholder="Project scope will appear here after generation…"
        />
      </div>

      <div className="wizard-scope-actions">
        <button
          type="button"
          className="btn-secondary btn-sm"
          onClick={onRegenerate}
          disabled={regenerating}
        >
          {regenerating ? (
            <>
              <span className="spinner" />
              Regenerating…
            </>
          ) : (
            'Regenerate scope'
          )}
        </button>
      </div>

      <div className="wizard-team-preview">
        <h4>Équipe dédiée — DOCX preview</h4>
        {validTeam.length === 0 ? (
          <p className="wizard-panel-desc wizard-team-placeholder-note">
            No team members defined — the offer will use the template placeholder row.
          </p>
        ) : (
          <div className="enterprise-table-wrap">
            <table className="enterprise-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Phone</th>
                </tr>
              </thead>
              <tbody>
                {validTeam.map((member) => (
                  <tr key={`${member.name}-${member.email}`}>
                    <td><strong>{member.name}</strong></td>
                    <td>{member.email || '—'}</td>
                    <td>{member.phone || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

function ExportStep({
  exporting,
  exportComplete,
  exportProposalId,
  onExport,
  onGoToHistory,
}) {
  if (exportComplete) {
    return (
      <div className="wizard-panel saas-card wizard-success">
        <div className="wizard-success-icon" aria-hidden="true">✓</div>
        <h3>Proposal exported successfully</h3>
        <p>
          Your technical offer PDF and DOCX have been generated. Download below or view in proposal history.
        </p>
        <div className="wizard-download-actions">
          <button
            type="button"
            className="btn-primary"
            onClick={() => openProposalPdf({ proposalId: exportProposalId })}
          >
            Download PDF
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => openProposalDocx(exportProposalId)}
          >
            Download DOCX
          </button>
          <button type="button" className="btn-secondary" onClick={onGoToHistory}>
            View proposal history
          </button>
        </div>
        {exportProposalId && (
          <p className="wizard-panel-desc" style={{ marginTop: '1rem' }}>
            DOCX: <a href={getProposalDocxUrl(exportProposalId)} target="_blank" rel="noopener noreferrer">
              {getProposalDocxUrl(exportProposalId)}
            </a>
          </p>
        )}
      </div>
    )
  }

  return (
    <div className="wizard-panel saas-card">
      <h3>Generate &amp; export</h3>
      <p className="wizard-panel-desc">
        Confirm to generate the final PDF and fill the DOCX template with your project scope and team table.
      </p>

      <button
        type="button"
        className="btn-primary btn-generate"
        onClick={onExport}
        disabled={exporting}
      >
        {exporting ? (
          <>
            <span className="spinner" />
            Generating documents…
          </>
        ) : (
          'Generate final documents'
        )}
      </button>
    </div>
  )
}

export default function ProposalWizard({ onComplete, onNotify }) {
  const [currentStep, setCurrentStep] = useState(1)
  const [uploadMeta, setUploadMeta] = useState(null)
  const [extractedText, setExtractedText] = useState('')
  const [selectedFileName, setSelectedFileName] = useState('')
  const [uploadLoading, setUploadLoading] = useState(false)
  const [uploadError, setUploadError] = useState('')

  const [proposedSolutionSummary, setProposedSolutionSummary] = useState('')
  const [teamMembers, setTeamMembers] = useState([createTeamMemberRow()])

  const [generatedProposal, setGeneratedProposal] = useState(null)
  const [proposalId, setProposalId] = useState(null)
  const [projectScope, setProjectScope] = useState('')

  const [generating, setGenerating] = useState(false)
  const [regenerating, setRegenerating] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [exportComplete, setExportComplete] = useState(false)
  const [exportProposalId, setExportProposalId] = useState(null)
  const [error, setError] = useState('')
  const [generationError, setGenerationError] = useState('')
  const [teamEmptyHint, setTeamEmptyHint] = useState('')

  const draftProposal = useMemo(
    () => buildDraftProposalForValidation({
      extractedText,
      uploadMeta,
      proposedSolutionSummary,
    }),
    [extractedText, uploadMeta, proposedSolutionSummary],
  )

  const documentText = useMemo(
    () => buildDocumentTextForGeneration({
      extractedText,
      uploadMeta,
      proposedSolutionSummary,
    }),
    [extractedText, uploadMeta, proposedSolutionSummary],
  )

  const step1Valid = Boolean(uploadMeta) && !uploadLoading && !uploadError
  const step2Valid = proposedSolutionSummary.trim().length > 0
  const step3Valid = projectScope.trim().length > 0 && !generating && !generationError

  const canGoNext = (() => {
    if (currentStep === 1) return step1Valid
    if (currentStep === 2) return step2Valid
    if (currentStep === 3) return step3Valid
    return false
  })()

  async function handleFileSelect(file) {
    setUploadError('')
    setError('')
    setSelectedFileName(file.name)
    setUploadLoading(true)
    setUploadMeta(null)
    setExtractedText('')

    try {
      const [uploadResult, localText] = await Promise.all([
        uploadCahierDesCharges(file),
        readLocalTextFile(file),
      ])
      setUploadMeta(uploadResult)
      if (localText) {
        setExtractedText(localText)
      }
    } catch (err) {
      const message = err?.message || 'Upload failed. Please try again.'
      setUploadError(message)
      setSelectedFileName('')
      setUploadMeta(null)
      setExtractedText('')
    } finally {
      setUploadLoading(false)
    }
  }

  function handleTeamMemberChange(index, field, value) {
    setTeamMembers((prev) => prev.map((row, i) => (
      i === index ? { ...row, [field]: value } : row
    )))
  }

  function handleAddTeamMember() {
    setTeamMembers((prev) => [...prev, createTeamMemberRow()])
  }

  function handleRemoveTeamMember(index) {
    setTeamMembers((prev) => (
      prev.length <= 1 ? prev : prev.filter((_, i) => i !== index)
    ))
  }

  async function runGeneration({ forRegenerate = false } = {}) {
    if (!documentText.trim()) {
      throw new Error('No document text available for generation.')
    }

    const setter = forRegenerate ? setRegenerating : setGenerating
    setter(true)
    setError('')
    setGenerationError('')

    try {
      const { proposal, proposalId: newId } = await generateProposal(documentText)
      const team = normalizeTeamMembers(teamMembers)
      const enriched = {
        ...proposal,
        proposed_solution: proposedSolutionSummary.trim(),
        team_members: team,
      }

      setGeneratedProposal(enriched)
      if (newId) setProposalId(newId)

      const scope = String(proposal.project_scope || '').trim()
      if (scope) {
        setProjectScope(scope)
      } else if (!forRegenerate) {
        setProjectScope('')
      }

      return enriched
    } finally {
      setter(false)
    }
  }

  async function handleNext() {
    if (!canGoNext) return

    if (currentStep === 2) {
      if (normalizeTeamMembers(teamMembers).length === 0) {
        setTeamEmptyHint('No team members added — the offer will use a placeholder row.')
      } else {
        setTeamEmptyHint('')
      }

      try {
        await runGeneration()
        setCurrentStep(3)
      } catch (err) {
        const message = err?.message || 'Proposal generation failed.'
        setGenerationError(message)
        setError(message)
        setCurrentStep(3)
        onNotify?.({ type: 'error', message })
      }
      return
    }

    if (currentStep < WIZARD_STEPS.length) {
      setCurrentStep((s) => s + 1)
    }
  }

  function handleBack() {
    if (currentStep > 1 && !generating && !exporting) {
      setError('')
      if (currentStep === 3) {
        setGenerationError('')
      }
      if (currentStep === 2) {
        setTeamEmptyHint('')
      }
      setCurrentStep((s) => s - 1)
    }
  }

  async function handleRegenerate() {
    try {
      await runGeneration({ forRegenerate: true })
      onNotify?.({ type: 'success', message: 'Project scope regenerated.' })
    } catch (err) {
      const message = err?.message || 'Regeneration failed.'
      setGenerationError(message)
      setError(message)
      onNotify?.({ type: 'error', message })
    }
  }

  async function handleRetryGeneration() {
    try {
      await runGeneration()
      onNotify?.({ type: 'success', message: 'Proposal generated successfully.' })
    } catch (err) {
      const message = err?.message || 'Proposal generation failed.'
      setGenerationError(message)
      setError(message)
      onNotify?.({ type: 'error', message })
    }
  }

  async function handleExport() {
    if (!generatedProposal || exporting) return

    setExporting(true)
    setError('')

    try {
      const team = normalizeTeamMembers(teamMembers)
      const finalProposal = {
        ...generatedProposal,
        project_scope: projectScope.trim(),
        proposed_solution: proposedSolutionSummary.trim(),
        team_members: team,
      }

      const savedId = await exportProposalPdf(finalProposal, proposalId)
      setExportProposalId(savedId)
      setExportComplete(true)
      onNotify?.({ type: 'success', message: 'Proposal exported. PDF and DOCX are ready.' })
      onComplete?.()
    } catch (err) {
      const message = err?.message || 'Export failed.'
      setError(message)
      onNotify?.({ type: 'error', message })
    } finally {
      setExporting(false)
    }
  }

  return (
    <motion.section
      className="proposal-wizard"
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <div className="wizard-hero saas-card">
        <p className="proposal-hero-label">New proposal</p>
        <h2>Guided proposal wizard</h2>
        <p>Upload the cahier des charges, complete presales review, preview scope, and export.</p>
        <StepIndicator currentStep={currentStep} />
      </div>

      {error && <div className="wizard-error" role="alert">{error}</div>}

      {currentStep === 1 && (
        <UploadStep
          uploadMeta={uploadMeta}
          uploadLoading={uploadLoading}
          uploadError={uploadError}
          selectedFileName={selectedFileName}
          onFileSelect={handleFileSelect}
        />
      )}

      {currentStep === 2 && (
        <ReviewStep
          draftProposal={draftProposal}
          proposedSolutionSummary={proposedSolutionSummary}
          onProposedSolutionChange={setProposedSolutionSummary}
          teamMembers={teamMembers}
          onTeamMemberChange={handleTeamMemberChange}
          onAddTeamMember={handleAddTeamMember}
          onRemoveTeamMember={handleRemoveTeamMember}
        />
      )}

      {teamEmptyHint && currentStep === 2 && (
        <p className="wizard-inline-hint" role="status">{teamEmptyHint}</p>
      )}

      {currentStep === 3 && (
        generating ? (
          <div className="wizard-panel saas-card wizard-loading-block">
            <LoadingSpinner size="lg" label="Generating structured proposal…" />
          </div>
        ) : (
          <PreviewStep
            projectScope={projectScope}
            onProjectScopeChange={setProjectScope}
            teamMembers={teamMembers}
            regenerating={regenerating}
            onRegenerate={handleRegenerate}
            generationError={generationError}
            onRetryGeneration={handleRetryGeneration}
          />
        )
      )}

      {currentStep === 4 && (
        <ExportStep
          exporting={exporting}
          exportComplete={exportComplete}
          exportProposalId={exportProposalId || proposalId}
          onExport={handleExport}
          onGoToHistory={() => onComplete?.({ goToHistory: true })}
        />
      )}

      <div className="wizard-nav saas-card">
        <button
          type="button"
          className="btn-secondary"
          onClick={handleBack}
          disabled={currentStep === 1 || generating || exporting || exportComplete}
        >
          Back
        </button>

        <div className="wizard-nav-right">
          {currentStep < 4 && !exportComplete && (
            <button
              type="button"
              className="btn-primary"
              onClick={handleNext}
              disabled={!canGoNext || generating}
            >
              {currentStep === 2 && generating ? (
                <>
                  <span className="spinner" />
                  Generating…
                </>
              ) : currentStep === 3 ? (
                'Continue to export'
              ) : (
                'Next'
              )}
            </button>
          )}
        </div>
      </div>
    </motion.section>
  )
}
