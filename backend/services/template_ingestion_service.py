"""
Template ingestion service for the Prologic knowledge base.

Extracts structured knowledge from the official Word template and writes
markdown files used as the foundation of the enterprise RAG system.

This module is independent from AI generation logic.
"""

from __future__ import annotations

import logging
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

KNOWLEDGE_BASE_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"
TEMPLATES_DIR = KNOWLEDGE_BASE_DIR / "templates"
EXTRACTED_DIR = KNOWLEDGE_BASE_DIR / "extracted"
DEFAULT_TEMPLATE_PATH = TEMPLATES_DIR / "prologic_template.docx"

# Output markdown files produced by build_knowledge_base().
OUTPUT_MARKDOWN_FILES: tuple[str, ...] = (
    "company_profile.md",
    "offer_structure.md",
    "writing_style.md",
    "methodology.md",
    "project_phases.md",
    "pma_system.md",
)

# Logical sections detected inside the official template.
LOGICAL_SECTIONS: tuple[str, ...] = (
    "company_presentation",
    "executive_summary_structure",
    "problem_analysis_style",
    "proposed_solution_structure",
    "network_design_style",
    "technology_stack_formatting",
    "implementation_plan_structure",
    "security_section_style",
    "cost_estimation_format",
    "risks_section_style",
    "methodology_pmp_agile",
    "pma_tool_references",
)

SKIP_STYLE_PREFIXES = ("toc", "table of figures")
SKIP_TEXT_PATTERNS = (
    re.compile(r"^table des mati", re.IGNORECASE),
    re.compile(r"^table des figures", re.IGNORECASE),
    re.compile(r"^figure\s+\d+", re.IGNORECASE),
    re.compile(r"^section\s*-\s*\d+\s*$", re.IGNORECASE),
)

SECTION_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "company_presentation",
        (
            "profile",
            "a propos de la societe",
            "a propos de la société",
            "notre vision",
            "notre mission",
            "nos valeurs",
            "equipe technique",
            "charte commerciale",
            "technologies maitrisees",
            "technologies maîtrisées",
            "partenaires de prologic",
            "clients de prologic",
            "lettres de remerciement",
            "prologic tunisie est une societe",
            "prologic tunisie est une société",
            "it system builder",
            "innovation",
            "integrite",
            "intégrité",
            "excellence",
            "esprit d'equipe",
            "esprit d'équipe",
        ),
    ),
    (
        "executive_summary_structure",
        (
            "scoop du projet",
            "presentation de l'offre",
            "présentation de l'offre",
            "contexte du projet",
            "resume executif",
            "résumé exécutif",
        ),
    ),
    (
        "problem_analysis_style",
        (
            "analyse",
            "besoin",
            "probleme",
            "problème",
            "enjeux",
            "contrainte",
        ),
    ),
    (
        "proposed_solution_structure",
        (
            "solution proposee",
            "solution proposée",
            "approche de service",
            "solutions reseau",
            "solutions réseau",
            "virtualisation",
            "cloud",
        ),
    ),
    (
        "network_design_style",
        (
            "reseau",
            "réseau",
            "network",
            "architecture",
            "infrastructures",
            "securite dpi",
            "sécurité dpi",
        ),
    ),
    (
        "technology_stack_formatting",
        (
            "technologies maitrisees",
            "technologies maîtrisées",
            "stack",
            "technolog",
        ),
    ),
    (
        "implementation_plan_structure",
        (
            "plan de mise",
            "implementation",
            "implémentation",
            "organisation des reunions",
            "organisation des réunions",
            "kickoff",
            "progress meeting",
            "closure meeting",
            "execution",
            "exécution",
        ),
    ),
    (
        "security_section_style",
        (
            "securite",
            "sécurité",
            "cyber security",
            "cybersecurity",
            "protection",
        ),
    ),
    (
        "cost_estimation_format",
        (
            "estimation",
            "cout",
            "coût",
            "budget",
            "tarif",
            "pricing",
        ),
    ),
    (
        "risks_section_style",
        (
            "risque",
            "risk",
            "attenuation",
            "atténuation",
            "mitigation",
        ),
    ),
    (
        "methodology_pmp_agile",
        (
            "methode pmp",
            "méthode pmp",
            "agile scrum",
            "methode agile",
            "méthode agile",
            "gestion de projet",
            "processus de gestion de projet",
            "pmo",
            "process",
        ),
    ),
    (
        "pma_tool_references",
        (
            "outil de gestion : pma",
            "outil de gestion: pma",
            "pma",
            "dashboarding",
            "diagramme de gantt",
            "reclamations clients",
            "réclamations clients",
            "suivi des projets actifs",
            "priorisation et echeanciers",
            "priorisation et échéanciers",
            "gestion des risques",
            "gestion des intervenants",
        ),
    ),
)


@dataclass(frozen=True)
class ParagraphRecord:
    """Normalized paragraph extracted from the Word template."""

    text: str
    style: str
    is_heading: bool


@dataclass
class TemplateKnowledge:
    """Structured knowledge extracted from the official Prologic template."""

    source_file: str
    sections: dict[str, str] = field(default_factory=dict)
    markdown_outputs: dict[str, str] = field(default_factory=dict)


def normalize_whitespace(text: str) -> str:
    """Collapse repeated spaces and normalize line breaks."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_text(text: str) -> str:
    """Clean a single paragraph while preserving professional wording."""
    cleaned = text.replace("\xa0", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def should_skip_paragraph(text: str, style: str) -> bool:
    """Skip table-of-contents entries, figure lists, and caption-only lines."""
    style_lower = style.lower()
    if any(style_lower.startswith(prefix) for prefix in SKIP_STYLE_PREFIXES):
        return True
    if style_lower == "caption":
        return True

    for pattern in SKIP_TEXT_PATTERNS:
        if pattern.search(text):
            return True

    return False


def is_heading_style(style: str, text: str) -> bool:
    """Detect heading-like paragraphs based on style name or numbering patterns."""
    if "heading" in style.lower():
        return True
    if re.match(r"^\d+(\.\d+)*\s+\S", text):
        return True
    if style.strip() in {"3", "4", "5", "6", "7"}:
        return True
    return False


def extract_paragraphs_from_docx(file_path: Path) -> list[ParagraphRecord]:
    """Load the DOCX file and return cleaned paragraph records."""
    try:
        from docx import Document
    except ImportError as exc:
        raise ImportError(
            "python-docx is required for template ingestion. Install python-docx first."
        ) from exc

    if not file_path.is_file():
        raise FileNotFoundError(f"Template file not found: {file_path}")

    document = Document(str(file_path))
    records: list[ParagraphRecord] = []

    for paragraph in document.paragraphs:
        raw_text = paragraph.text or ""
        text = clean_text(raw_text)
        if not text:
            continue

        style = paragraph.style.name if paragraph.style else "Normal"
        if should_skip_paragraph(text, style):
            continue

        records.append(
            ParagraphRecord(
                text=text,
                style=style,
                is_heading=is_heading_style(style, text),
            )
        )

    for table in document.tables:
        for row in table.rows:
            row_cells = [clean_text(cell.text) for cell in row.cells if clean_text(cell.text)]
            if not row_cells:
                continue
            row_text = " | ".join(dict.fromkeys(row_cells))
            records.append(
                ParagraphRecord(
                    text=row_text,
                    style="Table",
                    is_heading=False,
                )
            )

    return records


HEADING_SECTION_MAP: dict[str, str] = {
    "profile": "company_presentation",
    "a propos de la societe prologic tunisie": "company_presentation",
    "a propos de la société prologic tunisie": "company_presentation",
    "equipe technique de prologic tunisie": "company_presentation",
    "charte commerciale de prologic tunisie": "company_presentation",
    "technologies maitrisees": "technology_stack_formatting",
    "technologies maîtrisées": "technology_stack_formatting",
    "partenaires de prologic tunisie": "company_presentation",
    "clients de prologic tunisie": "company_presentation",
    "lettres de remerciement": "company_presentation",
    "scoop du projet": "executive_summary_structure",
    "mode de fonctionnement du projet": "implementation_plan_structure",
    "equipe dediee": "implementation_plan_structure",
    "equipe dédiée": "implementation_plan_structure",
    "outil de gestion : pma": "pma_tool_references",
    "outil de gestion: pma": "pma_tool_references",
}


def classify_paragraph(text: str) -> set[str]:
    """Map a paragraph to one or more logical template sections using keyword rules."""
    lowered = text.lower().strip()
    matched: set[str] = set()

    if lowered in HEADING_SECTION_MAP:
        matched.add(HEADING_SECTION_MAP[lowered])

    for section_name, keywords in SECTION_RULES:
        if any(keyword in lowered for keyword in keywords):
            matched.add(section_name)

    return matched


def group_content_into_sections(paragraphs: list[ParagraphRecord]) -> dict[str, list[str]]:
    """
    Group extracted paragraphs into logical consulting sections.

    Paragraphs are assigned only when keyword rules match.
    Unmatched content is excluded to avoid cross-section contamination.
    """
    grouped: dict[str, list[str]] = {name: [] for name in LOGICAL_SECTIONS}

    for record in paragraphs:
        matches = classify_paragraph(record.text)
        if not matches:
            continue

        for section_name in matches:
            if record.text not in grouped[section_name]:
                grouped[section_name].append(record.text)

    return grouped


def _section_to_markdown(title: str, lines: list[str]) -> str:
    """Convert grouped lines into a clean markdown section."""
    unique_lines: list[str] = []
    for line in lines:
        if line not in unique_lines:
            unique_lines.append(line)

    body = "\n\n".join(f"- {line}" if not line.startswith("-") else line for line in unique_lines)
    if not body:
        body = "_No direct content extracted from the template for this section._"

    return f"# {title}\n\n{body}\n"


def _default_section_guidance(section_name: str) -> str:
    """Provide consulting-grade fallback guidance when the template lacks direct text."""
    guidance = {
        "executive_summary_structure": (
            "Open with project scope, client context, and expected business outcome. "
            "Keep the tone formal and concise, aligned with Prologic offer introductions."
        ),
        "problem_analysis_style": (
            "Describe client constraints, current situation, and operational challenges. "
            "Use factual language and avoid assumptions not supported by client input."
        ),
        "proposed_solution_structure": (
            "Present the recommended solution as a structured response to the stated problem. "
            "Highlight Prologic service approach and technical differentiation."
        ),
        "network_design_style": (
            "Describe architecture layers, network segmentation, connectivity, and security controls."
        ),
        "technology_stack_formatting": (
            "List technologies as bullet groups by domain (infrastructure, security, development, cloud)."
        ),
        "implementation_plan_structure": (
            "Organize delivery by phases with milestones, responsibilities, and validation gates."
        ),
        "security_section_style": (
            "Document security measures, monitoring, access control, and compliance considerations."
        ),
        "cost_estimation_format": (
            "Present cost elements clearly. If amounts are unavailable, state that estimation requires detailed scoping."
        ),
        "risks_section_style": (
            "List project risks with impact and mitigation actions using a professional consulting tone."
        ),
    }
    return guidance.get(section_name, "Follow the official Prologic template structure and tone.")


def build_markdown_outputs(sections: dict[str, list[str]]) -> dict[str, str]:
    """Map extracted logical sections into the six knowledge-base markdown files."""
    def join_section(section_key: str, title: str) -> str:
        lines = sections.get(section_key, [])
        if len(lines) <= 2:
            lines = lines + [_default_section_guidance(section_key)]
        return _section_to_markdown(title, lines)

    company_lines = sections.get("company_presentation", [])
    company_md = _section_to_markdown("Prologic Tunisia — Company Profile", company_lines)

    offer_structure_md = "\n".join(
        [
            "# Prologic Tunisia — Offer Structure",
            "",
            "This structure is derived from the official Prologic technical offer template.",
            "",
            join_section("executive_summary_structure", "Executive Summary Structure"),
            join_section("problem_analysis_style", "Problem Analysis Style"),
            join_section("proposed_solution_structure", "Proposed Solution Structure"),
            join_section("network_design_style", "Network Design Style"),
            join_section("technology_stack_formatting", "Technology Stack Formatting"),
            join_section("implementation_plan_structure", "Implementation Plan Structure"),
            join_section("security_section_style", "Security Section Style"),
            join_section("cost_estimation_format", "Cost Estimation Format"),
            join_section("risks_section_style", "Risks Section Style"),
        ]
    )

    writing_lines = []
    for key in (
        "executive_summary_structure",
        "problem_analysis_style",
        "proposed_solution_structure",
        "security_section_style",
        "cost_estimation_format",
        "risks_section_style",
    ):
        writing_lines.extend(sections.get(key, [])[:3])
    writing_lines.extend(
        [
            "Use formal enterprise French suitable for client-facing consulting documents.",
            "Prefer structured paragraphs and bullet lists for clarity.",
            "Maintain a professional, factual tone without marketing exaggeration.",
            "Reference Prologic commitments, quality values, and client satisfaction principles.",
        ]
    )
    writing_style_md = _section_to_markdown("Prologic Writing Style", writing_lines)

    methodology_lines = []
    methodology_lines.extend(sections.get("methodology_pmp_agile", []))
    methodology_lines.extend(sections.get("implementation_plan_structure", [])[:5])
    methodology_md = _section_to_markdown("Prologic Delivery Methodology", methodology_lines)

    project_phase_lines = sections.get("implementation_plan_structure", [])
    if not project_phase_lines:
        project_phase_lines = [
            "Kickoff Meeting: align objectives, roles, and responsibilities.",
            "Progress Meeting: monitor progress, risks, and resource adjustments.",
            "Closure Meeting: validate deliverables and collect client feedback.",
        ]
    project_phases_md = _section_to_markdown("Project Phases and Meetings", project_phase_lines)

    pma_lines = sections.get("pma_tool_references", [])
    if not pma_lines:
        pma_lines = [_default_section_guidance("pma_tool_references")]
    pma_system_md = _section_to_markdown("PMA Project Management System", pma_lines)

    return {
        "company_profile.md": normalize_whitespace(company_md),
        "offer_structure.md": normalize_whitespace(offer_structure_md),
        "writing_style.md": normalize_whitespace(writing_style_md),
        "methodology.md": normalize_whitespace(methodology_md),
        "project_phases.md": normalize_whitespace(project_phases_md),
        "pma_system.md": normalize_whitespace(pma_system_md),
    }


def extract_template_knowledge(file_path: str) -> TemplateKnowledge:
    """
    Extract structured knowledge from the official Prologic Word template.

    Args:
        file_path: Path to the source .docx template file.

    Returns:
        TemplateKnowledge containing grouped sections and generated markdown payloads.
    """
    source = Path(file_path).resolve()
    paragraphs = extract_paragraphs_from_docx(source)
    grouped = group_content_into_sections(paragraphs)

    sections: dict[str, str] = {}
    for section_name in LOGICAL_SECTIONS:
        lines = grouped.get(section_name, [])
        content = normalize_whitespace("\n\n".join(lines))
        if not content:
            content = _default_section_guidance(section_name)
        sections[section_name] = content

    markdown_outputs = build_markdown_outputs(grouped)

    logger.info(
        "Extracted template knowledge from %s (%d paragraphs, %d logical sections)",
        source,
        len(paragraphs),
        len(sections),
    )

    return TemplateKnowledge(
        source_file=str(source),
        sections=sections,
        markdown_outputs=markdown_outputs,
    )


def write_markdown_outputs(markdown_outputs: dict[str, str], output_dir: Path) -> dict[str, Path]:
    """Write generated markdown files to the extracted knowledge directory."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    for filename in OUTPUT_MARKDOWN_FILES:
        content = markdown_outputs.get(filename, "")
        target = output_dir / filename
        target.write_text(content + "\n", encoding="utf-8")
        written[filename] = target
        logger.info("Wrote knowledge file: %s", target)

    return written


def build_knowledge_base(
    template_path: str | None = None,
    *,
    output_dir: Path | None = None,
) -> dict[str, Path]:
    """
    Build the complete knowledge base from the official Prologic template.

    Steps:
    1. Read the Word template
    2. Extract and classify content
    3. Write markdown knowledge files to knowledge_base/extracted/

    Returns:
        Mapping of markdown filename to written file path.
    """
    source = Path(template_path) if template_path else DEFAULT_TEMPLATE_PATH
    destination = output_dir or EXTRACTED_DIR

    knowledge = extract_template_knowledge(str(source))
    written_files = write_markdown_outputs(knowledge.markdown_outputs, destination)

    logger.info(
        "Knowledge base built from %s -> %d markdown files in %s",
        source,
        len(written_files),
        destination,
    )

    return written_files


def install_default_template(source_path: str) -> Path:
    """
    Copy an external Word template into the knowledge_base/templates folder.

    Useful for bootstrapping the pipeline from the official document path.
    """
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    target = DEFAULT_TEMPLATE_PATH
    shutil.copy2(source_path, target)
    logger.info("Installed template to %s", target)
    return target
