import { useMemo } from 'react'
import { buildPresalesValidation } from '../utils/presalesValidation'
import './PresalesValidation.css'

function SeverityBadge({ severity }) {
  const cls = severity.toLowerCase()
  return <span className={`risk-severity severity-${cls}`}>{severity}</span>
}

function PresalesValidation({ proposal }) {
  const report = useMemo(() => buildPresalesValidation(proposal), [proposal])
  const {
    intro,
    projectAnalysis,
    weightedScoring,
    missingInformation,
    risks,
    recommendations,
    clientQuestions,
    projectReadiness,
    presalesDecision,
  } = report

  return (
    <section className="presales-validation saas-card" aria-label="AI Presales Validation">
      <div className="presales-validation-header">
        <span className="presales-validation-icon" aria-hidden="true">🔍</span>
        <div>
          <h3>AI Presales Validation</h3>
          <p className="presales-validation-subtitle">
            Senior presales engineering review — automated from proposal data
          </p>
        </div>
      </div>

      <p className="presales-intro">{intro}</p>

      <div className="presales-validation-grid">
        {/* Project Analysis */}
        <div className="presales-subsection presales-subsection-analysis">
          <h4><span aria-hidden="true">📐</span> Project Analysis</h4>
          <div className="analysis-metrics">
            <div className="analysis-metric">
              <span className="metric-label">Project Size</span>
              <span className="metric-value">{projectAnalysis.projectSize}</span>
            </div>
            <div className="analysis-metric">
              <span className="metric-label">Complexity</span>
              <span className="metric-value">{projectAnalysis.complexity}</span>
            </div>
            <div className="analysis-metric">
              <span className="metric-label">Total Duration</span>
              <span className="metric-value">{projectAnalysis.totalDuration}</span>
            </div>
            <div className="analysis-metric">
              <span className="metric-label">Sizing Confidence</span>
              <span className={`metric-value confidence-badge confidence-${projectAnalysis.sizingConfidence.toLowerCase()}`}>
                {projectAnalysis.sizingConfidence}
              </span>
            </div>
          </div>
        </div>

        {/* Weighted Engineering Score */}
        <div className="presales-subsection presales-subsection-wide">
          <h4><span aria-hidden="true">📊</span> Engineering Score</h4>
          <div className="weighted-score-header">
            <span className="presales-score-value">{weightedScoring.totalScore}/100</span>
            <span className="weighted-score-label">Weighted presales assessment</span>
          </div>
          <div className="weighted-categories">
            {weightedScoring.categories.map((cat) => (
              <div key={cat.id} className="weighted-category-row">
                <div className="weighted-category-meta">
                  <span className="weighted-category-name">{cat.label}</span>
                  <span className="weighted-category-points">{cat.score}/{cat.max}</span>
                </div>
                <div className="weighted-category-track">
                  <div
                    className="weighted-category-fill"
                    style={{ width: `${(cat.score / cat.max) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Missing Information */}
        <div className="presales-subsection presales-subsection-wide">
          <h4><span aria-hidden="true">⚠</span> Missing Information</h4>
          {missingInformation.length === 0 ? (
            <p className="presales-empty-note">No critical discovery gaps identified at this stage.</p>
          ) : (
            <div className="missing-info-list">
              {missingInformation.map((item) => (
                <article key={item.title} className="missing-info-card">
                  <div className="missing-info-title-row">
                    <strong>{item.title}</strong>
                    <span className="missing-status">{item.status}</span>
                  </div>
                  <dl className="missing-info-dl">
                    <div>
                      <dt>Why it matters</dt>
                      <dd>{item.reason}</dd>
                    </div>
                    <div>
                      <dt>Engineering impact</dt>
                      <dd>{item.impact}</dd>
                    </div>
                  </dl>
                </article>
              ))}
            </div>
          )}
        </div>

        {/* Risks */}
        <div className="presales-subsection presales-subsection-wide">
          <h4><span aria-hidden="true">🚨</span> Engineering Risks</h4>
          {risks.length === 0 ? (
            <p className="presales-empty-note">No material engineering risks identified.</p>
          ) : (
            <div className="risk-card-list">
              {risks.map((risk) => (
                <article key={risk.title} className="risk-engineering-card">
                  <div className="risk-card-header">
                    <strong>{risk.title}</strong>
                    <SeverityBadge severity={risk.severity} />
                  </div>
                  <p className="risk-explanation">{risk.explanation}</p>
                  <p className="risk-mitigation">
                    <span>Mitigation:</span> {risk.mitigation}
                  </p>
                </article>
              ))}
            </div>
          )}
        </div>

        {/* Recommendations */}
        <div className="presales-subsection">
          <h4><span aria-hidden="true">✅</span> Engineering Recommendations</h4>
          {recommendations.length === 0 ? (
            <p className="presales-empty-note">Design aligns with enterprise best practices.</p>
          ) : (
            <ul className="presales-recommendation-list">
              {recommendations.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          )}
        </div>

        {/* Client Questions */}
        <div className="presales-subsection">
          <h4><span aria-hidden="true">❓</span> Discovery Questions</h4>
          <ul className="presales-checklist">
            {clientQuestions.map((q) => (
              <li key={q}>
                <span className="checklist-box" aria-hidden="true" />
                {q}
              </li>
            ))}
          </ul>
        </div>

        {/* Project Readiness */}
        <div className="presales-subsection presales-subsection-wide presales-readiness-block">
          <h4><span aria-hidden="true">🎯</span> Project Readiness</h4>
          <div className="readiness-body">
            <div className="readiness-stats">
              <span className="readiness-percent">{projectReadiness.percentage}%</span>
              <span className={`presales-readiness readiness-${projectReadiness.color}`}>
                {projectReadiness.status}
              </span>
            </div>
            <div
              className="presales-progress-track"
              role="progressbar"
              aria-valuenow={projectReadiness.percentage}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className={`presales-progress-fill fill-${projectReadiness.color}`}
                style={{ width: `${projectReadiness.percentage}%` }}
              />
            </div>
          </div>
        </div>

        {/* Presales Decision */}
        <div className="presales-subsection presales-subsection-wide presales-decision-block">
          <h4><span aria-hidden="true">📋</span> Presales Decision</h4>
          <p className="presales-decision-text">{presalesDecision}</p>
        </div>
      </div>
    </section>
  )
}

export default PresalesValidation
