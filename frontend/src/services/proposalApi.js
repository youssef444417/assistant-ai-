import {
  API_BASE,
  api,
  fetchProposalPdfBlob,
  getApiErrorMessage,
  openProposalPdf,
  uploadCahierDesCharges,
} from './api'

function extractErrorMessage(error, fallback) {
  return getApiErrorMessage(error, fallback)
}

export async function readLocalTextFile(file) {
  const name = file.name.toLowerCase()
  if (!name.endsWith('.txt')) {
    return null
  }

  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = () => reject(new Error('Failed to read text file.'))
    reader.readAsText(file)
  })
}

export function buildDocumentTextForGeneration({
  extractedText,
  uploadMeta,
  proposedSolutionSummary,
}) {
  const sections = []

  if (extractedText?.trim()) {
    sections.push(extractedText.trim())
  } else if (uploadMeta) {
    sections.push(
      [
        `Cahier des charges: ${uploadMeta.original_filename}`,
        `File type: ${uploadMeta.file_type}`,
        `Server extraction: ${uploadMeta.char_count} characters, ${uploadMeta.word_count} words.`,
      ].join('\n'),
    )
  }

  if (proposedSolutionSummary?.trim()) {
    sections.push(`Engineer proposed solution summary:\n${proposedSolutionSummary.trim()}`)
  }

  return sections.join('\n\n').trim()
}

export function buildDraftProposalForValidation({
  extractedText,
  uploadMeta,
  proposedSolutionSummary,
}) {
  const requirements = extractedText?.trim()
    || (uploadMeta
      ? `Uploaded document: ${uploadMeta.original_filename} (${uploadMeta.char_count} characters extracted).`
      : '')

  return {
    client_requirements: requirements,
    proposed_solution: proposedSolutionSummary || '',
    executive_summary: '',
    presales_analysis: {},
    missing_sizing_fields: [],
  }
}

export async function generateProposal(documentText) {
  try {
    const { data } = await api.post('/generate-proposal', {
      document_text: documentText,
    })

    if (!data?.success || !data?.proposal) {
      throw new Error(data?.error || 'Failed to generate proposal')
    }

    return {
      proposal: data.proposal,
      proposalId: data.id || null,
    }
  } catch (error) {
    throw new Error(extractErrorMessage(error, 'Failed to generate proposal'))
  }
}

export async function exportProposalPdf(proposal, proposalId) {
  const { data } = await api.post('/api/v1/proposals/export-pdf', {
    proposal,
    proposal_id: proposalId,
  })

  if (!data?.success || !data?.proposal_id) {
    throw new Error('Failed to export proposal PDF')
  }

  return data.proposal_id
}

export function getProposalDocxUrl(proposalId) {
  const base = API_BASE.replace(/\/$/, '')
  return `${base}/storage/proposals/proposal_${proposalId}.docx`
}

export function openProposalDocx(proposalId) {
  const url = getProposalDocxUrl(proposalId)
  window.open(url, '_blank', 'noopener,noreferrer')
}

export async function generateAndDownloadProposal(documentText) {
  try {
    const { proposal, proposalId } = await generateProposal(documentText)
    const savedId = await exportProposalPdf(proposal, proposalId)
    await openProposalPdf({ proposalId: savedId })
    return { proposal, proposalId: savedId }
  } catch (error) {
    throw new Error(extractErrorMessage(error, 'Something went wrong. Please try again.'))
  }
}

export {
  api,
  fetchProposalPdfBlob,
  openProposalPdf,
  uploadCahierDesCharges,
}
