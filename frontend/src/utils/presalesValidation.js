/**
 * Senior Presales Engineer validation — Prologic engineering logic (no AI call).
 */

export const PRESALES_INTRO =
  'Presales is the engineering phase where customer requirements are validated before implementation. The objective is to verify technical feasibility, identify risks, estimate infrastructure sizing, detect missing information, and determine project readiness.'

const SCORE_WEIGHTS = {
  customerRequirements: 25,
  infrastructureDefinition: 20,
  security: 15,
  networkServices: 20,
  projectScope: 10,
  discoveryCompletion: 10,
}

const PM_RISK_PATTERN =
  /late delivery|unexpected meeting|schedule issue|project delay|stakeholder|resource constraint|budget overrun|change request|timeline slip|communication gap/i

function parseCount(value) {
  if (value === null || value === undefined) return null
  if (typeof value === 'number' && value > 0) return value
  const text = String(value).trim()
  if (!text || /to be confirmed|tbc|unknown|n\/a/i.test(text)) return null
  const match = text.match(/\d+/)
  return match ? Number(match[0]) : null
}

function isMissing(value) {
  if (value === null || value === undefined || value === '') return true
  if (typeof value === 'string' && /to be confirmed|tbc|unknown|n\/a/i.test(value.trim())) return true
  return false
}

function hasSectionValue(value) {
  if (value === null || value === undefined || value === '') return false
  if (Array.isArray(value)) return value.length > 0
  if (typeof value === 'object') return Object.keys(value).length > 0
  return true
}

function proposalText(proposal) {
  const parts = []
  ;[
    'executive_summary',
    'client_requirements',
    'proposed_solution',
    'network_architecture',
    'network_design',
    'problem_analysis',
    'security_architecture',
    'security',
    'conclusion',
  ].forEach((key) => {
    const val = proposal?.[key]
    if (typeof val === 'string') parts.push(val)
  })
  return parts.join(' ').toLowerCase()
}

function hasHardware(proposal) {
  const hw = proposal?.recommended_hardware
  const tech = proposal?.technical_recommendations?.equipment
  return (Array.isArray(hw) && hw.length > 0) || (Array.isArray(tech) && tech.length > 0)
}

function extractSignals(proposal) {
  const analysis = proposal?.presales_analysis || {}
  const text = proposalText(proposal)
  const missingFields = proposal?.missing_sizing_fields || []

  const employees = parseCount(analysis.employees)
  const branches = parseCount(analysis.branches)

  return {
    employees,
    branches,
    bandwidth: analysis.bandwidth,
    bandwidthMissing: isMissing(analysis.bandwidth) || missingFields.some((f) => /bandwidth/i.test(f)),
    employeesMissing: employees === null,
    branchesMissing: branches === null,
    infrastructureMissing: !/existing|incumbent|legacy|current infrastructure|as-built/i.test(text),
    rackMissing: !/rack|cabinet|server room|datacenter|comm room/i.test(text),
    firewall: Boolean(analysis.firewall_required),
    wifi: Boolean(analysis.wifi_required),
    vpn: Boolean(analysis.vpn_required),
    ad: Boolean(analysis.active_directory),
    voip: Boolean(analysis.voip),
    cloud: Boolean(analysis.cloud),
    monitoring: Boolean(analysis.monitoring),
    redundancy: Boolean(analysis.redundancy),
    sizingConfidence: String(proposal?.sizing_confidence || 'LOW').toUpperCase(),
    preliminary: Boolean(proposal?.preliminary_recommendations),
    missingFields,
    text,
    hasClient: Boolean(proposal?.client) && !/to be confirmed/i.test(String(proposal?.client || '')),
    hasExecutiveSummary: hasSectionValue(proposal?.executive_summary),
    hasClientRequirements: hasSectionValue(proposal?.client_requirements),
    hasNetworkArch: hasSectionValue(proposal?.network_architecture) || hasSectionValue(proposal?.network_design),
    hasSecurityArch: hasSectionValue(proposal?.security_architecture) || hasSectionValue(proposal?.security),
    hasObjectives: hasSectionValue(proposal?.objectives),
    hasProposedSolution: hasSectionValue(proposal?.proposed_solution),
    hasCost: hasSectionValue(proposal?.cost_estimation),
    hasHardware: hasHardware(proposal),
    hasTimeline: Array.isArray(proposal?.project_timeline) && proposal.project_timeline.length > 0,
  }
}

/** Classify from employee count — never "To Be Confirmed". */
function inferProjectSize(signals) {
  const { employees } = signals
  if (employees === null) return 'Unknown'
  if (employees <= 50) return 'Small Business'
  if (employees <= 250) return 'Medium Business'
  if (employees <= 1000) return 'Large Enterprise'
  return 'Enterprise'
}

function inferComplexity(signals) {
  let points = 0

  if (signals.employees !== null) {
    if (signals.employees > 500) points += 3
    else if (signals.employees > 250) points += 2
    else if (signals.employees > 50) points += 1
  }
  if (signals.branches !== null && signals.branches > 1) points += 2
  if (signals.branches !== null && signals.branches > 5) points += 1
  if (signals.vpn) points += 2
  if (signals.wifi) points += 1
  if (signals.voip) points += 1
  if (signals.firewall) points += 1
  if (signals.cloud) points += 1
  if (signals.monitoring) points += 1
  if (signals.redundancy) points += 1

  if (points >= 9) return 'Very High'
  if (points >= 6) return 'High'
  if (points >= 3) return 'Medium'
  return 'Low'
}

function inferTotalDuration(signals) {
  const size = inferProjectSize(signals)
  switch (size) {
    case 'Small Business':
      return '2–3 Weeks'
    case 'Medium Business':
      return '5–7 Weeks'
    case 'Large Enterprise':
      return '8–10 Weeks'
    case 'Enterprise':
      return '10–16 Weeks'
    default: {
      const complexity = inferComplexity(signals)
      if (complexity === 'Very High') return '10–16 Weeks'
      if (complexity === 'High') return '8–10 Weeks'
      if (complexity === 'Medium') return '5–7 Weeks'
      return '2–3 Weeks'
    }
  }
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, Math.round(value)))
}

function computeWeightedScores(signals) {
  const text = signals.text
  const size = inferProjectSize(signals)

  let customerRequirements = 0
  if (signals.hasClient) customerRequirements += 6
  if (signals.hasExecutiveSummary) customerRequirements += 5
  if (signals.hasClientRequirements) customerRequirements += 8
  if (!signals.employeesMissing) customerRequirements += 6
  if (!signals.branchesMissing || !signals.vpn) customerRequirements += 4

  let infrastructureDefinition = 0
  if (!signals.bandwidthMissing) infrastructureDefinition += 7
  if (signals.hasNetworkArch) infrastructureDefinition += 5
  if (signals.hasHardware) infrastructureDefinition += 4
  if (!signals.infrastructureMissing) infrastructureDefinition += 4
  if (!signals.rackMissing || size === 'Small Business') infrastructureDefinition += 3

  let security = 0
  if (signals.firewall) security += 5
  if (signals.hasSecurityArch) security += 4
  if (signals.redundancy) security += 3
  if (signals.monitoring) security += 2
  if (/mfa|segmentation|vlan|802\.1x|zero trust/i.test(text)) security += 2

  let networkServices = 0
  if (signals.wifi && /coverage|survey|access point|\bap\b/i.test(text)) networkServices += 6
  else if (signals.wifi) networkServices += 3
  if (signals.vpn && /vpn|sd-wan|ipsec|tunnel/i.test(text)) networkServices += 6
  else if (signals.vpn) networkServices += 3
  if (signals.voip && /qos|voice vlan|sip/i.test(text)) networkServices += 4
  else if (signals.voip) networkServices += 2
  if (/isp|fiber|mpls|wan|carrier/i.test(text)) networkServices += 4
  else if (!signals.vpn) networkServices += 2

  let projectScope = 0
  if (signals.hasObjectives) projectScope += 2
  if (signals.hasProposedSolution) projectScope += 3
  if (signals.hasTimeline) projectScope += 2
  if (signals.hasCost) projectScope += 3

  let discoveryCompletion = 0
  if (signals.sizingConfidence === 'HIGH') discoveryCompletion += 10
  else if (signals.sizingConfidence === 'MEDIUM') discoveryCompletion += 6
  else discoveryCompletion += 3

  const categories = [
    { id: 'customerRequirements', label: 'Customer Requirements', max: SCORE_WEIGHTS.customerRequirements, score: clamp(customerRequirements, 0, SCORE_WEIGHTS.customerRequirements) },
    { id: 'infrastructureDefinition', label: 'Infrastructure Definition', max: SCORE_WEIGHTS.infrastructureDefinition, score: clamp(infrastructureDefinition, 0, SCORE_WEIGHTS.infrastructureDefinition) },
    { id: 'security', label: 'Security', max: SCORE_WEIGHTS.security, score: clamp(security, 0, SCORE_WEIGHTS.security) },
    { id: 'networkServices', label: 'Network Services', max: SCORE_WEIGHTS.networkServices, score: clamp(networkServices, 0, SCORE_WEIGHTS.networkServices) },
    { id: 'projectScope', label: 'Project Scope', max: SCORE_WEIGHTS.projectScope, score: clamp(projectScope, 0, SCORE_WEIGHTS.projectScope) },
    { id: 'discoveryCompletion', label: 'Discovery Completion', max: SCORE_WEIGHTS.discoveryCompletion, score: clamp(discoveryCompletion, 0, SCORE_WEIGHTS.discoveryCompletion) },
  ]

  let totalScore = categories.reduce((sum, c) => sum + c.score, 0)

  if (signals.employeesMissing) totalScore -= 10
  if (signals.branchesMissing && (signals.vpn || signals.text.includes('branch'))) totalScore -= 10
  if (signals.bandwidthMissing) totalScore -= 10
  if (signals.infrastructureMissing) totalScore -= 5
  if (signals.rackMissing && size !== 'Small Business') totalScore -= 5

  if (signals.firewall) totalScore += 5
  if (signals.vpn) totalScore += 5
  if (signals.wifi) totalScore += 5
  if (signals.monitoring) totalScore += 5
  if (signals.redundancy) totalScore += 5

  const criticalMissingCount = [
    signals.employeesMissing,
    signals.branchesMissing && (signals.vpn || (signals.branches !== null && signals.branches > 1)),
    signals.bandwidthMissing,
    signals.infrastructureMissing,
    signals.rackMissing && size !== 'Small Business',
  ].filter(Boolean).length

  if (criticalMissingCount >= 4) {
    totalScore = Math.min(totalScore, 35)
  } else if (criticalMissingCount >= 3) {
    totalScore = Math.min(totalScore, 50)
  }

  totalScore = clamp(totalScore, 0, 100)
  return { categories, totalScore }
}

const MISSING_CATALOG = [
  {
    id: 'bandwidth',
    title: 'Internet Bandwidth',
    detect: (s) => s.bandwidthMissing,
    reason: 'Committed throughput defines NGFW sizing, VPN tunnel capacity, SD-WAN policies, and ISP circuit selection.',
    impact: 'Perimeter and WAN hardware cannot be finalized without validated bandwidth per site.',
  },
  {
    id: 'employees',
    title: 'User / Employee Count',
    detect: (s) => s.employeesMissing,
    reason: 'Port density, wireless AP count, licensing, and support scope scale directly with user population.',
    impact: 'Access-layer switch and wireless BOM remain indicative only.',
  },
  {
    id: 'branches',
    title: 'Branch / Site Count',
    detect: (s) => s.branchesMissing && (s.vpn || s.text.includes('branch')),
    reason: 'Each remote site adds edge security, switching, WAN termination, and staging logistics.',
    impact: 'Multi-site rollout phasing and SD-WAN edge count cannot be engineered.',
  },
  {
    id: 'existing-infra',
    title: 'Existing Infrastructure',
    detect: (s) => s.infrastructureMissing && (s.firewall || s.hasHardware || s.hasNetworkArch),
    reason: 'Migration windows, cable reuse, and coexistence depend on the current switching and routing estate.',
    impact: 'Cutover sequencing and integration effort are undefined.',
  },
  {
    id: 'rack',
    title: 'Rack / Server Room Capacity',
    detect: (s) => s.rackMissing && inferProjectSize(s) !== 'Small Business',
    reason: 'RU availability, power circuits, and cooling determine form factor and UPS runtime.',
    impact: 'Physical design and installation logistics require on-site validation.',
  },
  {
    id: 'wifi-coverage',
    title: 'Wireless Coverage',
    detect: (s) => s.wifi && !/coverage|floor|meeting room|sqm|site survey|heatmap/i.test(s.text),
    reason: 'AP placement and controller licensing require floor plans and user density per zone.',
    impact: 'Wireless BOM and cabling scope cannot be committed.',
  },
  {
    id: 'power',
    title: 'Power / UPS Redundancy',
    detect: (s) => inferProjectSize(s) !== 'Small Business' && !/ups|power redundancy|generator|pdu/i.test(s.text),
    reason: 'Network availability depends on protected power for core, security, and aggregation layers.',
    impact: 'Resilience design cannot be certified without electrical audit.',
  },
]

function buildMissingInformation(signals) {
  return MISSING_CATALOG.filter((item) => item.detect(signals)).map((item) => ({
    title: item.title,
    status: 'Missing',
    reason: item.reason,
    impact: item.impact,
  }))
}

function buildRisks(signals) {
  const risks = []
  const text = signals.text
  const size = inferProjectSize(signals)

  const add = (title, severity, explanation, mitigation) => {
    if (!risks.some((r) => r.title === title)) {
      risks.push({ title, severity, explanation, mitigation })
    }
  }

  if (!signals.redundancy && (signals.firewall || signals.vpn)) {
    add(
      'Single Point of Failure',
      'High',
      'Perimeter or WAN path lacks defined redundancy — a single device or circuit outage would interrupt production traffic.',
      'Engineer HA firewall pair and dual WAN with automated failover validated in acceptance testing.',
    )
  }

  if (signals.bandwidthMissing && (signals.firewall || signals.vpn)) {
    add(
      'Bandwidth Unknown',
      'High',
      'Internet throughput is not confirmed while NGFW and VPN are in scope — undersizing causes performance collapse under load.',
      'Obtain carrier commit rates per site and size security appliances with 30–40% throughput headroom.',
    )
  }

  if (signals.infrastructureMissing && (signals.firewall || signals.hasHardware)) {
    add(
      'Existing Infrastructure Unknown',
      'Medium',
      'Incumbent switches, routers, and cabling plant are not documented — migration risk and port reuse are unquantified.',
      'Execute technical inventory during discovery workshop and produce as-built diagrams.',
    )
  }

  if (signals.wifi && !/coverage|survey|heatmap|floor plan/i.test(text)) {
    add(
      'Wireless Coverage Unknown',
      'Medium',
      'Access point count and placement depend on floor area, wall materials, and user density — not yet validated.',
      'Commission wireless site survey and define SSID, RF, and guest isolation policy.',
    )
  }

  if (size !== 'Small Business' && !/ups|power redundancy|generator|dual feed/i.test(text)) {
    add(
      'Power Redundancy Unknown',
      'Medium',
      'Electrical resilience for network closets and security stack has not been confirmed.',
      'Audit power feeds, install UPS for core stack, and document runtime requirements.',
    )
  }

  if (!signals.redundancy && (signals.vpn || (signals.branches !== null && signals.branches > 1))) {
    add(
      'No Backup ISP',
      'High',
      'Sites depend on a single WAN provider — carrier outage would isolate branch or HQ operations.',
      'Provision diverse secondary link (fiber, LTE, or MPLS backup) with SD-WAN or policy-based routing.',
    )
  }

  if ((signals.cloud || signals.ad) && !/disaster|backup|dr plan|bcp|replication|failover/i.test(text)) {
    add(
      'No Disaster Recovery',
      'Medium',
      'Identity or application tiers lack stated RPO/RTO — recovery objectives for network-dependent services are undefined.',
      'Define DR targets and align backup, replication, and network failover procedures.',
    )
  }

  if ((signals.branches !== null && signals.branches > 1) && !/fiber|ftth|last.mile|carrier quote/i.test(text)) {
    add(
      'Fiber Availability Unknown',
      'Low',
      'Branch connectivity media and lead times are not validated with local carriers.',
      'Request feasibility study and formal quotes for each remote site before WAN design lock.',
    )
  }

  return risks.slice(0, 8)
}

function buildRecommendations(signals) {
  const recs = []
  const text = signals.text
  const size = inferProjectSize(signals)

  if (signals.wifi && !/site survey|survey/i.test(text)) {
    recs.push('Perform wireless site survey to validate AP density, coverage, and interference before BOM lock.')
  }
  if (signals.bandwidthMissing) {
    recs.push('Validate internet bandwidth (symmetric/asymmetric) with the client and ISP for each site.')
  }
  if (signals.infrastructureMissing) {
    recs.push('Inventory existing infrastructure — switches, firewalls, cabling, and patch panels — during discovery.')
  }
  if ((signals.ad || signals.voip || signals.wifi) && !/vlan|segmentation/i.test(text)) {
    recs.push('Design VLAN segmentation for users, servers, voice, guest, and management traffic.')
  }
  if (signals.firewall && !/ha |high availability|active.passive|cluster/i.test(text)) {
    recs.push('Deploy HA firewall pair at the perimeter with tested failover and change control.')
  }
  if (size !== 'Small Business' && !/ups|uninterruptible/i.test(text)) {
    recs.push('Implement UPS protection for core switches, firewalls, and aggregation devices.')
  }
  if (signals.ad && !/mfa|multi.factor|2fa/i.test(text)) {
    recs.push('Enable MFA for privileged accounts, VPN users, and administrative access paths.')
  }
  if (signals.preliminary || signals.sizingConfidence !== 'HIGH') {
    recs.push('Prepare preliminary Bill of Materials marked for validation pending discovery sign-off.')
  }
  if (signals.rackMissing && size !== 'Small Business') {
    recs.push('Validate rack capacity, power, and cooling in the server room before hardware ordering.')
  }
  if ((signals.branches !== null && signals.branches > 1) && !/fiber|carrier|mpls/i.test(text)) {
    recs.push('Confirm fiber or carrier availability and lead times for all branch locations.')
  }
  if (!signals.monitoring && signals.firewall) {
    recs.push('Configure centralized monitoring and alerting for security and network infrastructure.')
  }
  if (signals.voip && !/qos|voice vlan/i.test(text)) {
    recs.push('Engineer QoS and dedicated voice VLAN end-to-end for VoIP quality of service.')
  }
  if (size === 'Enterprise' || size === 'Large Enterprise') {
    recs.push('Plan phased rollout by site cluster to de-risk cutover and limit production impact.')
  }
  if (size === 'Small Business' && signals.hasHardware) {
    recs.push('Confirm single-site cabling paths and closet location before installation scheduling.')
  }

  return [...new Set(recs)].slice(0, 10)
}

function buildClientQuestions(signals) {
  const questions = []
  const text = signals.text
  const size = inferProjectSize(signals)

  if (signals.firewall) {
    questions.push('What NGFW platform is currently deployed and how many security policies require migration?')
  }
  if (signals.bandwidthMissing) {
    questions.push('What is the contracted download/upload bandwidth (Mbps or Gbps) at headquarters and each branch?')
  }
  if (signals.infrastructureMissing) {
    questions.push('Which switch and router models are in production today, and what is their end-of-support status?')
  }
  if (signals.wifi) {
    questions.push('How many floors, meeting rooms, and warehouse zones require Wi-Fi 6 coverage?')
    questions.push('Is a dedicated guest wireless network with captive portal required?')
  }
  if (signals.rackMissing && size !== 'Small Business') {
    questions.push('How many rack units are available, and what is the power budget per circuit in the comms room?')
  }
  if (signals.vpn || (signals.branches !== null && signals.branches > 1)) {
    questions.push('Which WAN technology is available at each site — fiber, MPLS, LTE, or broadband?')
  }
  if (signals.voip) {
    questions.push('How many concurrent voice calls and softphone users must the network support at peak?')
  }
  if (signals.ad) {
    questions.push('How is Active Directory structured — number of domains, sites, and domain controller locations?')
  }
  if (signals.redundancy) {
    questions.push('What uptime SLA is required, and has dual power or dual ISP been budgeted?')
  }
  questions.push('What user and site growth is expected over the next 3–5 years for capacity planning?')
  if (signals.monitoring) {
    questions.push('Which SIEM or NMS platform should receive logs from firewalls, switches, and authentication?')
  }
  if (!/cctv|access control|badge/i.test(text) && size !== 'Small Business') {
    questions.push('Will IP cameras or access control systems share the proposed network infrastructure?')
  }

  return [...new Set(questions)].slice(0, 10)
}

function readinessFromScore(score) {
  if (score >= 90) return 'READY FOR FINAL COMMERCIAL OFFER'
  if (score >= 70) return 'READY FOR TECHNICAL PROPOSAL'
  if (score >= 40) return 'PRELIMINARY DESIGN'
  return 'CLIENT DISCOVERY REQUIRED'
}

function scoreColor(score) {
  if (score >= 90) return 'green'
  if (score >= 70) return 'green'
  if (score >= 40) return 'orange'
  return 'red'
}

function buildPresalesDecision(totalScore, signals, missing, readiness) {
  const size = inferProjectSize(signals)
  const duration = inferTotalDuration(signals)
  const status = readiness

  const opening =
    totalScore >= 70
      ? 'The available information is sufficient to prepare a preliminary technical proposal.'
      : totalScore >= 40
        ? 'The available information supports a preliminary design direction, but engineering validation remains incomplete.'
        : 'The available information is insufficient for a firm technical or commercial commitment at this stage.'

  let body = ''
  if (missing.length > 0) {
    const bullets = missing.map((m) => `• ${m.title}`).join('\n')
    body =
      `Before finalizing the Bill of Materials, the following items must be validated:\n\n${bullets}\n\n` +
      'Following the technical discovery workshop, Prologic will finalize the architecture, infrastructure sizing, implementation schedule, and commercial offer.'
  } else {
    body =
      'Critical discovery gaps are limited. Prologic recommends a focused validation session to confirm design assumptions, ' +
      'then proceeding to finalize the Bill of Materials, implementation schedule, and commercial offer.'
  }

  const bomNote =
    totalScore >= 90 && missing.length <= 1
      ? 'The Bill of Materials may be progressed toward final commercial submission after confirmation of the remaining inputs.'
      : totalScore >= 70
        ? 'The Bill of Materials should be issued as a technical proposal with quantities subject to discovery sign-off.'
        : 'The Bill of Materials must remain preliminary until discovery closes the identified gaps.'

  const closing = `This ${size} engagement is estimated at ${duration} for design, deployment, and acceptance. Readiness status: ${status}. ${bomNote}`

  return `${opening}\n\n${body}\n\n${closing}`
}

/**
 * @param {object} proposal
 * @returns {object} Full senior presales engineering review
 */
export function buildPresalesValidation(proposal) {
  const signals = extractSignals(proposal || {})
  const missingInformation = buildMissingInformation(signals)
  const risks = buildRisks(signals)
  const recommendations = buildRecommendations(signals)
  const clientQuestions = buildClientQuestions(signals)
  const weighted = computeWeightedScores(signals)
  const totalScore = weighted.totalScore
  const readiness = readinessFromScore(totalScore)

  return {
    intro: PRESALES_INTRO,
    projectAnalysis: {
      projectSize: inferProjectSize(signals),
      complexity: inferComplexity(signals),
      totalDuration: inferTotalDuration(signals),
      sizingConfidence: signals.sizingConfidence,
    },
    weightedScoring: {
      categories: weighted.categories,
      totalScore,
      color: scoreColor(totalScore),
    },
    missingInformation,
    risks,
    recommendations,
    clientQuestions,
    projectReadiness: {
      percentage: totalScore,
      color: scoreColor(totalScore),
      status: readiness,
    },
    presalesDecision: buildPresalesDecision(
      totalScore,
      signals,
      missingInformation,
      readiness,
    ),
  }
}
