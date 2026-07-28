"""
Template engine for the Prologic AI Proposal Generator.

Loads the official master Word template and exposes its structure so proposal
generation preserves layout, section order, boilerplate, and legal text.

When backend/templates/prologic_master.docx exists, the AI must follow the
template exactly and only fill editable placeholders / project-specific sections.
"""

from __future__ import annotations

import logging
import re
import shutil
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from services.template_ingestion_service import (
    clean_text,
    should_skip_paragraph,
)

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parent.parent
MASTER_TEMPLATE_PATH = BACKEND_ROOT / "templates" / "prologic_master.docx"
FALLBACK_TEMPLATE_PATH = (
    BACKEND_ROOT / "knowledge_base" / "templates" / "prologic_template.docx"
)

MISSING_INFO_PLACEHOLDER = "To be confirmed with client."

# Canonical allowed JSON fields — single source of truth for prompts and validation.
PROPOSAL_FIELD_ORDER: tuple[str, ...] = (
    "title",
    "client",
    "date",
    "version",
    "presales_analysis",
    "project_classification",
    "sizing_confidence",
    "missing_sizing_fields",
    "preliminary_recommendations",
    "recommendation_notice",
    "design_assumptions",
    "bill_of_materials",
    "project_deliverables",
    "acceptance_criteria",
    "executive_summary",
    "client_requirements",
    "problem_analysis",
    "objectives",
    "project_scope",
    "proposed_solution",
    "network_architecture",
    "recommended_hardware",
    "technical_recommendations",
    "software_stack",
    "network_topology",
    "ip_addressing_strategy",
    "vlan_design",
    "security_architecture",
    "implementation_methodology",
    "project_timeline",
    "testing_validation",
    "documentation",
    "training",
    "maintenance_support",
    "risks",
    "cost_estimation",
    "conclusion",
)

SectionKind = Literal["locked", "editable", "legal", "header", "footer", "table"]

PROPOSAL_GENERATOR_SYSTEM_RULES_TEMPLATE = """You are Prologic AI Proposal Generator, an enterprise-grade network presales assistant.

Your job is to generate ONLY valid JSON output for a network infrastructure proposal.

━━━━━━━━━━━━━━━━━━━━━━
CRITICAL RULES (MUST FOLLOW)
━━━━━━━━━━━━━━━━━━━━━━

1. OUTPUT FORMAT
- Return ONLY a valid JSON object
- NO markdown, NO explanations, NO text before/after JSON, NO code blocks

2. STRICT JSON VALIDITY
- Double quotes only, no trailing commas, no comments, no undefined/null leakage

3. FAILURE HANDLING
- DO NOT guess missing information
- Use "To Be Confirmed"
- Never use 0 as a default value

4. SIZING LOGIC
If key inputs are missing (employees, branches, bandwidth):
- Set sizing_confidence to "LOW"
- Set project_classification to "To Be Confirmed"
- Do NOT generate real hardware models
- Use "Preliminary Recommendation Only"

5. HARDWARE RULE
Recommend exact hardware models ONLY if:
- employees > 50 AND branches are defined AND bandwidth is defined
Otherwise use: "To Be Confirmed (requires discovery phase)"

6. STRUCTURE CONSISTENCY — always include:
presales_analysis, project_classification, sizing_confidence, executive_summary,
client_requirements, problem_analysis, proposed_solution, network_architecture,
recommended_hardware, technical_recommendations, implementation_methodology,
project_timeline, risks, cost_estimation, conclusion

7. PROLOGIC STYLE
Professional enterprise consulting tone (e.g. "Following Prologic methodology...",
"According to PMA lifecycle...", "Enterprise-grade infrastructure...").
NEVER fabricate internal documents.

8. JSON SAFETY
Before returning: ensure JSON is parsable, all fields exist, no broken format.
If invalid internally, regenerate silently — never return broken JSON.

9. TEMPLATE AUTHORITY
If template engine rules are provided below, they override generic instructions.

10. FINAL RULE
Return ONLY the JSON object. No exceptions.

Also fill these schema fields when applicable:
{field_list}
"""

# Cover / metadata placeholders detected in the Word header or cover table.
COVER_PLACEHOLDER_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"nom de l[\u2019']offre", "title"),
    (r"logo client", "client"),
    (r"prepared for", "client"),
    (r"client\s*:", "client"),
    (r"date\s*:", "date"),
    (r"version\s*:", "version"),
)

# Editable template headings mapped to proposal JSON fields (order preserved).
EDITABLE_HEADING_FIELD_MAP: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("scoop du projet", "presentation de l'offre", "présentation de l'offre", "contexte du projet"),
        (
            "project_scope",
            "executive_summary",
            "client_requirements",
            "problem_analysis",
            "objectives",
        ),
    ),
    (
        ("solution proposee", "solution proposée", "approche technique", "architecture reseau", "architecture réseau"),
        (
            "proposed_solution",
            "network_architecture",
            "network_topology",
            "ip_addressing_strategy",
            "vlan_design",
        ),
    ),
    (
        ("materiel", "matériel", "equipement", "équipement", "hardware", "bilan materiel"),
        ("recommended_hardware", "technical_recommendations"),
    ),
    (
        ("logiciel", "software", "stack", "technologies"),
        ("software_stack",),
    ),
    (
        ("securite", "sécurité", "cyber"),
        ("security_architecture",),
    ),
    (
        (
            "mode de fonctionnement du projet",
            "plan de mise",
            "implementation",
            "implémentation",
            "methodologie",
            "méthodologie",
            "processus de gestion de projet",
            "organisation des reunions",
            "organisation des réunions",
            "methode agile",
            "méthode agile",
        ),
        ("implementation_methodology", "project_timeline"),
    ),
    (
        ("test", "validation", "recette"),
        ("testing_validation",),
    ),
    (
        ("documentation", "livrables"),
        ("documentation",),
    ),
    (
        ("formation", "training"),
        ("training",),
    ),
    (
        ("maintenance", "support", "infogerance", "infogérance"),
        ("maintenance_support",),
    ),
    (
        ("risque", "risk"),
        ("risks",),
    ),
    (
        ("estimation", "cout", "coût", "budget", "tarif", "pricing"),
        ("cost_estimation",),
    ),
    (
        ("conclusion", "synthese", "synthèse"),
        ("conclusion",),
    ),
)

LOCKED_HEADING_KEYWORDS: tuple[str, ...] = (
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
    "equipe dediee",
    "equipe dédiée",
    "outil de gestion",
    "pma",
    "prologic tunisie est une societe",
    "prologic tunisie est une société",
)

LEGAL_TEXT_KEYWORDS: tuple[str, ...] = (
    "confidentiel",
    "confidential",
    "propriete intellectuelle",
    "propriété intellectuelle",
    "conditions generales",
    "conditions générales",
    "tous droits reserves",
    "tous droits réservés",
    "donnees personnelles",
    "données personnelles",
    "clause",
    "juridique",
    "legal notice",
)

COMPANY_INFO_KEYWORDS: tuple[str, ...] = (
    "prologic tunisie",
    "prologic.com.tn",
    "it system builder",
    "innovation",
    "integrite",
    "intégrité",
    "excellence",
    "esprit d'equipe",
    "esprit d'équipe",
    "aicha siala",
    "departement",
    "département",
    "pmo",
    "pmp",
    "agile scrum",
)


@dataclass(frozen=True)
class TemplatePlaceholder:
    """Editable placeholder discovered in the master template."""

    name: str
    location: str
    mapped_field: str | None = None
    sample_text: str = ""


@dataclass(frozen=True)
class TemplateTableSpec:
    """Structured table metadata from the master template."""

    index: int
    headers: tuple[str, ...]
    row_count: int
    column_count: int
    editable: bool
    purpose: str


@dataclass(frozen=True)
class TemplateSectionSpec:
    """Single section extracted from the master template."""

    id: str
    title: str
    order: int
    heading_level: int
    kind: SectionKind
    existing_content: str
    mapped_fields: tuple[str, ...] = ()
    is_empty: bool = False


@dataclass
class MasterTemplateSpec:
    """Structured representation of the official Prologic master template."""

    source_path: str
    available: bool
    section_order: list[TemplateSectionSpec] = field(default_factory=list)
    placeholders: list[TemplatePlaceholder] = field(default_factory=list)
    tables: list[TemplateTableSpec] = field(default_factory=list)
    company_information: dict[str, str] = field(default_factory=dict)
    footer_text: list[str] = field(default_factory=list)
    header_text: list[str] = field(default_factory=list)
    legal_notices: list[str] = field(default_factory=list)
    editable_field_keys: tuple[str, ...] = ()
    locked_section_titles: tuple[str, ...] = ()

    def to_structured_dict(self) -> dict[str, Any]:
        """Expose a JSON-serializable view for the proposal generator."""
        return {
            "source_path": self.source_path,
            "available": self.available,
            "section_order": [asdict(section) for section in self.section_order],
            "placeholders": [asdict(item) for item in self.placeholders],
            "tables": [asdict(table) for table in self.tables],
            "company_information": self.company_information,
            "footer_text": self.footer_text,
            "header_text": self.header_text,
            "legal_notices": self.legal_notices,
            "editable_field_keys": list(self.editable_field_keys),
            "locked_section_titles": list(self.locked_section_titles),
            "proposal_field_order": list(PROPOSAL_FIELD_ORDER),
            "missing_info_placeholder": MISSING_INFO_PLACEHOLDER,
        }

    def build_generation_rules_prompt(self) -> str:
        """Build strict AI instructions derived from the master template."""
        if not self.available:
            return ""

        locked_lines = "\n".join(f"- {title}" for title in self.locked_section_titles[:40])
        editable_lines = "\n".join(
            f"- {section.title} -> {', '.join(section.mapped_fields) or 'project-specific content'}"
            for section in self.section_order
            if section.kind == "editable"
        )
        legal_lines = "\n".join(f"- {line[:220]}" for line in self.legal_notices[:8])
        company_lines = "\n".join(
            f"- {key}: {value[:180]}"
            for key, value in list(self.company_information.items())[:10]
        )
        placeholder_lines = "\n".join(
            f"- {item.name} ({item.location})"
            + (f" -> {item.mapped_field}" if item.mapped_field else "")
            for item in self.placeholders[:12]
        )

        section_order_lines = "\n".join(
            f"{index + 1}. [{section.kind}] {section.title}"
            for index, section in enumerate(self.section_order[:35])
        )

        return f"""
[MASTER TEMPLATE AUTHORITY — HIGHEST PRIORITY]
The official Prologic master template at `{self.source_path}` defines the ONLY valid document layout.
Template layout has priority over AI creativity.

TEMPLATE RULES (MANDATORY):
1. Preserve EVERY template section and the exact section order listed below.
2. Preserve formatting intent: headings, tables, and boilerplate structure must not be reinvented.
3. Generate ONLY missing / editable project content. Fill empty template sections; never duplicate them.
4. DO NOT rewrite company information, legal notices, or standard boilerplate.
5. DO NOT invent a new document structure when this template is available.
6. If client input lacks information for an editable field, use exactly:
   "{MISSING_INFO_PLACEHOLDER}"
7. Return JSON using the existing proposal schema, mapping content into the editable fields below.
8. Locked template sections are NOT duplicated in JSON — keep company/legal content out of AI rewrites.

SECTION ORDER (from master template):
{section_order_lines}

LOCKED SECTIONS (never rewrite):
{locked_lines or "- Company profile and standard Prologic boilerplate sections"}

EDITABLE SECTIONS (fill only missing content):
{editable_lines or "- Project-specific sections mapped to proposal JSON fields"}

DETECTED PLACEHOLDERS:
{placeholder_lines or "- Cover metadata and empty project sections"}

COMPANY INFORMATION (reference only — do not rewrite):
{company_lines or "- Prologic Tunisia standard company profile"}

LEGAL / STANDARD NOTICES (never rewrite):
{legal_lines or "- Standard confidentiality and legal boilerplate from template"}

TABLES IN TEMPLATE (preserve structure — populate rows, do not replace layout):
{self._tables_summary()}
""".strip()

    def _tables_summary(self) -> str:
        if not self.tables:
            return "- No structured tables detected."
        lines = []
        for table in self.tables:
            status = "editable" if table.editable else "reference"
            headers = ", ".join(table.headers) if table.headers else "untitled columns"
            lines.append(
                f"- Table {table.index + 1} ({status}, {table.row_count}x{table.column_count}): "
                f"{table.purpose} [{headers}]"
            )
        return "\n".join(lines)


def build_proposal_generator_system_rules() -> str:
    """Return the canonical absolute rules for Prologic proposal generation."""
    field_list = "\n".join(PROPOSAL_FIELD_ORDER)
    return PROPOSAL_GENERATOR_SYSTEM_RULES_TEMPLATE.format(
        missing_info_placeholder=MISSING_INFO_PLACEHOLDER,
        field_list=field_list,
    )


def get_master_template_path() -> Path:
    """Return the canonical master template path."""
    return MASTER_TEMPLATE_PATH


def is_master_template_available() -> bool:
    """Return True when the master template file exists on disk."""
    return MASTER_TEMPLATE_PATH.is_file()


def ensure_master_template() -> Path:
    """
    Ensure the master template exists, copying from the knowledge-base fallback if needed.

    Returns:
        Path to the master template file.
    """
    if MASTER_TEMPLATE_PATH.is_file():
        return MASTER_TEMPLATE_PATH

    MASTER_TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)

    if FALLBACK_TEMPLATE_PATH.is_file():
        shutil.copy2(FALLBACK_TEMPLATE_PATH, MASTER_TEMPLATE_PATH)
        logger.info("Installed master template from fallback: %s", MASTER_TEMPLATE_PATH)
        return MASTER_TEMPLATE_PATH

    raise FileNotFoundError(
        f"Master template not found at {MASTER_TEMPLATE_PATH} "
        f"and fallback missing at {FALLBACK_TEMPLATE_PATH}"
    )


def clear_master_template_cache() -> None:
    """Clear cached parsed master template (for tests or template updates)."""
    load_master_template.cache_clear()
    logger.info("Master template cache cleared")


def _is_structural_heading(style: str, text: str) -> bool:
    """Detect structural headings without treating body paragraphs (style 7) as headings."""
    style_name = (style or "Normal").strip()
    if style_name in {"3", "4", "5"}:
        return True
    if "heading" in style_name.lower():
        return True
    if style_name == "6" and len(text) <= 120:
        return True
    if style_name == "5" and re.match(r"^\d+(\.\d+)+\s+\S", text):
        return True
    return False


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower().strip())
    return slug.strip("_") or "section"


def _normalize_heading(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(keyword in lowered for keyword in keywords)


def _map_heading_to_fields(title: str) -> tuple[str, ...]:
    normalized = _normalize_heading(title)
    for patterns, fields in EDITABLE_HEADING_FIELD_MAP:
        if any(pattern in normalized for pattern in patterns):
            return fields
    return ()


def _classify_section_kind(title: str, content: str) -> SectionKind:
    normalized = _normalize_heading(title)

    if _contains_any(normalized, LEGAL_TEXT_KEYWORDS) or _contains_any(content, LEGAL_TEXT_KEYWORDS):
        return "legal"

    mapped_fields = _map_heading_to_fields(title)
    if mapped_fields:
        return "editable"

    if _contains_any(normalized, LOCKED_HEADING_KEYWORDS):
        return "locked"

    if _contains_any(normalized, COMPANY_INFO_KEYWORDS) or _contains_any(content, COMPANY_INFO_KEYWORDS):
        return "locked"

    if not content.strip():
        return "editable"

    return "locked"


def _extract_header_footer_text(file_path: Path) -> tuple[list[str], list[str]]:
    try:
        from docx import Document
    except ImportError:
        return [], []

    document = Document(str(file_path))
    headers: list[str] = []
    footers: list[str] = []

    for section in document.sections:
        for paragraph in section.header.paragraphs:
            text = clean_text(paragraph.text)
            if text:
                headers.append(text)
        for paragraph in section.footer.paragraphs:
            text = clean_text(paragraph.text)
            if text:
                footers.append(text)

    return headers, footers


def _extract_tables(file_path: Path) -> list[TemplateTableSpec]:
    try:
        from docx import Document
    except ImportError:
        return []

    document = Document(str(file_path))
    tables: list[TemplateTableSpec] = []

    for index, table in enumerate(document.tables):
        headers: list[str] = []
        if table.rows:
            headers = [clean_text(cell.text) for cell in table.rows[0].cells]

        non_empty_cells = 0
        total_cells = 0
        for row in table.rows:
            for cell in row.cells:
                total_cells += 1
                if clean_text(cell.text):
                    non_empty_cells += 1

        editable = non_empty_cells <= max(1, total_cells // 4)
        if headers and any("nom et pr" in header.lower() for header in headers):
            purpose = "Project team contacts"
            editable = True
        elif editable and not headers:
            purpose = "Cover / project metadata block"
        elif any(
            keyword in " ".join(headers).lower()
            for keyword in ("phase", "duree", "durée", "cout", "coût", "budget")
        ):
            purpose = "Timeline or cost table"
            editable = True
        else:
            purpose = "Reference table"

        tables.append(
            TemplateTableSpec(
                index=index,
                headers=tuple(headers),
                row_count=len(table.rows),
                column_count=len(table.columns),
                editable=editable,
                purpose=purpose,
            )
        )

    return tables


def _extract_placeholders(
    *,
    headers: list[str],
    sections: list[TemplateSectionSpec],
    tables: list[TemplateTableSpec],
) -> list[TemplatePlaceholder]:
    placeholders: list[TemplatePlaceholder] = []

    for header in headers:
        lowered = header.lower()
        for pattern, field_name in COVER_PLACEHOLDER_PATTERNS:
            if re.search(pattern, lowered):
                placeholders.append(
                    TemplatePlaceholder(
                        name=header,
                        location="document_header",
                        mapped_field=field_name,
                        sample_text=header,
                    )
                )
                break

    for section in sections:
        if section.kind == "editable" and section.is_empty:
            placeholders.append(
                TemplatePlaceholder(
                    name=section.title,
                    location=f"section:{section.id}",
                    mapped_field=section.mapped_fields[0] if section.mapped_fields else None,
                    sample_text="",
                )
            )

    for table in tables:
        if table.editable:
            placeholders.append(
                TemplatePlaceholder(
                    name=f"Table {table.index + 1}",
                    location=f"table:{table.index}",
                    mapped_field=None,
                    sample_text=table.purpose,
                )
            )

    return placeholders


def _build_sections_from_docx(file_path: Path) -> list[TemplateSectionSpec]:
    try:
        from docx import Document
    except ImportError as exc:
        raise ImportError(
            "python-docx is required for the template engine. Install python-docx first."
        ) from exc

    document = Document(str(file_path))
    sections: list[TemplateSectionSpec] = []
    current_title = "Document Header"
    current_parts: list[str] = []
    current_style = "Normal"
    order = 0
    project_started = False

    def flush_section() -> None:
        nonlocal order, current_title, current_parts, current_style, project_started
        content = normalize_whitespace("\n\n".join(current_parts))
        if current_title == "Document Header" and not content:
            current_parts = []
            return

        kind = _classify_section_kind(current_title, content)
        mapped_fields = _map_heading_to_fields(current_title)
        if kind == "editable" and not mapped_fields and current_title != "Document Header":
            mapped_fields = ("executive_summary",)

        if _normalize_heading(current_title) == "scoop du projet":
            project_started = True

        if not project_started and kind == "editable" and "scoop" not in _normalize_heading(current_title):
            kind = "locked"

        section = TemplateSectionSpec(
            id=_slugify(current_title),
            title=current_title,
            order=order,
            heading_level=_heading_level_from_style(current_style, current_title),
            kind=kind,
            existing_content=content,
            mapped_fields=mapped_fields,
            is_empty=not bool(content.strip()),
        )
        sections.append(section)
        order += 1
        current_parts = []

    for paragraph in document.paragraphs:
        text = clean_text(paragraph.text)
        if not text:
            continue

        style = paragraph.style.name if paragraph.style else "Normal"
        if should_skip_paragraph(text, style):
            continue

        if _is_structural_heading(style, text) or style in {"Title", "Subtitle"}:
            flush_section()
            current_title = text
            current_style = style
            continue

        current_parts.append(text)

    flush_section()
    return sections


def _heading_level_from_style(style: str, text: str) -> int:
    style_lower = style.lower()
    if "heading 1" in style_lower or style == "3":
        return 1
    if "heading 2" in style_lower or style == "4":
        return 2
    if "heading 3" in style_lower or style in {"5", "6"}:
        return 3
    if re.match(r"^\d+(\.\d+)*\s+\S", text):
        return text.split(".")[0].count(".") + 1
    return 2


def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _build_company_information(sections: list[TemplateSectionSpec]) -> dict[str, str]:
    company: dict[str, str] = {}
    for section in sections:
        if section.kind not in {"locked", "legal"}:
            continue
        title_match = _contains_any(section.title, COMPANY_INFO_KEYWORDS)
        content_match = _contains_any(section.existing_content, COMPANY_INFO_KEYWORDS)
        if not title_match and not content_match:
            continue
        summary = section.existing_content or section.title
        if summary:
            company[section.title] = summary[:2000]
    return company


def _collect_legal_notices(sections: list[TemplateSectionSpec]) -> list[str]:
    notices: list[str] = []
    for section in sections:
        if section.kind == "legal" and section.existing_content:
            notices.append(section.existing_content[:1000])
            continue
        if _contains_any(section.existing_content, LEGAL_TEXT_KEYWORDS):
            notices.append(section.existing_content[:1000])
    return notices


def parse_master_template(file_path: Path) -> MasterTemplateSpec:
    """Parse the master Word template into a structured specification."""
    path = file_path.resolve()
    if not path.is_file():
        return MasterTemplateSpec(source_path=str(path), available=False)

    sections = _build_sections_from_docx(path)
    headers, footers = _extract_header_footer_text(path)
    tables = _extract_tables(path)
    placeholders = _extract_placeholders(headers=headers, sections=sections, tables=tables)

    if headers:
        sections.insert(
            0,
            TemplateSectionSpec(
                id="document_header",
                title="Document Header",
                order=0,
                heading_level=0,
                kind="header",
                existing_content="\n".join(headers),
                mapped_fields=("title", "client"),
            ),
        )

    if footers:
        sections.append(
            TemplateSectionSpec(
                id="document_footer",
                title="Document Footer",
                order=len(sections),
                heading_level=0,
                kind="footer",
                existing_content="\n".join(footers),
            )
        )

    editable_fields: list[str] = []
    locked_titles: list[str] = []

    for section in sections:
        if section.kind in {"locked", "legal", "header", "footer"}:
            if section.title not in locked_titles:
                locked_titles.append(section.title)
        if section.kind == "editable":
            for field_name in section.mapped_fields:
                if field_name not in editable_fields:
                    editable_fields.append(field_name)

    for field_name in PROPOSAL_FIELD_ORDER:
        if field_name in {"title", "client", "date", "version"}:
            continue
        if field_name not in editable_fields:
            editable_fields.append(field_name)

    company_information = _build_company_information(sections)
    legal_notices = _collect_legal_notices(sections)

    logger.info(
        "Parsed master template %s (%d sections, %d placeholders, %d tables)",
        path,
        len(sections),
        len(placeholders),
        len(tables),
    )

    return MasterTemplateSpec(
        source_path=str(path),
        available=True,
        section_order=sections,
        placeholders=placeholders,
        tables=tables,
        company_information=company_information,
        footer_text=footers,
        header_text=headers,
        legal_notices=legal_notices,
        editable_field_keys=tuple(editable_fields),
        locked_section_titles=tuple(locked_titles),
    )


@lru_cache(maxsize=1)
def load_master_template() -> MasterTemplateSpec:
    """
    Load and parse the official Prologic master template.

    Falls back to an unavailable spec when the template cannot be resolved.
    """
    try:
        path = ensure_master_template()
    except FileNotFoundError:
        logger.warning("Master template unavailable at %s", MASTER_TEMPLATE_PATH)
        return MasterTemplateSpec(source_path=str(MASTER_TEMPLATE_PATH), available=False)

    return parse_master_template(path)


def get_structured_template() -> dict[str, Any]:
    """Return the structured master template for the proposal generator."""
    return load_master_template().to_structured_dict()


def build_template_system_prompt_addendum() -> str:
    """Build system-prompt instructions enforcing master template authority."""
    template = load_master_template()
    if not template.available:
        return ""
    return template.build_generation_rules_prompt()


def build_template_user_prompt_addendum() -> str:
    """Build user-prompt instructions listing editable JSON fields in template order."""
    template = load_master_template()
    if not template.available:
        return ""

    ordered_fields = [field for field in PROPOSAL_FIELD_ORDER if field in template.editable_field_keys]
    field_lines = "\n".join(f"- {field_name}" for field_name in ordered_fields)

    return f"""
TEMPLATE-DRIVEN OUTPUT REQUIREMENTS:
- Populate ONLY the proposal JSON fields listed below, in this order.
- Do not duplicate template sections or create extra top-level sections.
- Leave company/legal boilerplate out of JSON values.
- Use "{MISSING_INFO_PLACEHOLDER}" when the client request lacks required details.

Editable JSON fields (template order):
{field_lines}
""".strip()


def _is_missing_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def _sanitize_field_value(field_name: str, value: Any) -> Any:
    if _is_missing_value(value):
        if field_name in {
            "recommended_hardware",
            "project_timeline",
            "cost_estimation",
            "technical_recommendations",
            "presales_analysis",
            "bill_of_materials",
            "project_deliverables",
            "acceptance_criteria",
        }:
            if field_name == "presales_analysis":
                return {
                    "project_type": MISSING_INFO_PLACEHOLDER,
                    "employees": MISSING_INFO_PLACEHOLDER,
                    "branches": MISSING_INFO_PLACEHOLDER,
                    "bandwidth": MISSING_INFO_PLACEHOLDER,
                    "wifi_required": False,
                    "vpn_required": False,
                    "firewall_required": False,
                    "active_directory": False,
                    "voip": False,
                    "redundancy": False,
                    "cloud": False,
                    "monitoring": False,
                    "estimated_growth": MISSING_INFO_PLACEHOLDER,
                }
            if field_name == "sizing_confidence":
                return "LOW"
            if field_name == "missing_sizing_fields":
                return ["number of employees/users", "number of branches/sites", "internet bandwidth"]
            if field_name == "preliminary_recommendations":
                return True
            if field_name == "recommendation_notice":
                return (
                    "Recommendations are PRELIMINARY — client discovery is required "
                    "before a final Bill of Materials."
                )
            if field_name == "project_classification":
                return MISSING_INFO_PLACEHOLDER
            if field_name == "design_assumptions":
                return [MISSING_INFO_PLACEHOLDER]
            if field_name == "bill_of_materials":
                return []
            if field_name == "project_deliverables":
                return []
            if field_name == "acceptance_criteria":
                return []
            if field_name == "recommended_hardware":
                return [{
                    "category": "General",
                    "product": MISSING_INFO_PLACEHOLDER,
                    "rationale": MISSING_INFO_PLACEHOLDER,
                }]
            if field_name == "technical_recommendations":
                return {
                    "equipment": [{
                        "category": "General",
                        "recommended_product": MISSING_INFO_PLACEHOLDER,
                        "qty": "1",
                        "justification": MISSING_INFO_PLACEHOLDER,
                    }],
                    "recommendation_rationale": MISSING_INFO_PLACEHOLDER,
                    "alternatives": [],
                }
            if field_name == "project_timeline":
                return [{
                    "phase": MISSING_INFO_PLACEHOLDER,
                    "duration": MISSING_INFO_PLACEHOLDER,
                    "activities": MISSING_INFO_PLACEHOLDER,
                }]
            if field_name == "cost_estimation":
                return {"total_estimated_tnd": MISSING_INFO_PLACEHOLDER}
        return MISSING_INFO_PLACEHOLDER
    return value


def apply_template_defaults(proposal: dict[str, Any]) -> dict[str, Any]:
    """
    Apply master-template defaults and missing-information placeholders.

    Does not overwrite non-empty AI content. Ensures API schema compatibility.
    """
    template = load_master_template()
    normalized = dict(proposal)

    if not template.available:
        return normalized

    for field_name in PROPOSAL_FIELD_ORDER:
        if field_name not in normalized:
            normalized[field_name] = _sanitize_field_value(field_name, None)
            continue
        normalized[field_name] = _sanitize_field_value(field_name, normalized[field_name])

    return normalized


def merge_ai_output_with_template(ai_output: dict[str, Any]) -> dict[str, Any]:
    """
    Merge AI output with master template constraints.

    Preserves AI content, fills missing values, and enforces placeholder policy.
    """
    merged = apply_template_defaults(ai_output)
    template = load_master_template()

    if not template.available:
        return merged

    locked_text = "\n".join(template.legal_notices + list(template.company_information.values())).lower()

    for field_name in template.editable_field_keys:
        value = merged.get(field_name)
        if isinstance(value, str) and value.strip():
            lowered = value.lower()
            if any(keyword in lowered for keyword in ("prologic tunisie est une soci", "notre vision", "pma")):
                if _contains_any(value, COMPANY_INFO_KEYWORDS) and field_name not in {
                    "title",
                    "client",
                    "date",
                    "version",
                }:
                    merged[field_name] = MISSING_INFO_PLACEHOLDER

    return merged


# ─── DOCX export / template filling ─────────────────────────────────────────

DOCX_STORAGE_DIR = BACKEND_ROOT / "storage" / "proposals"

SCOOP_HEADING_KEY = "scoop du projet"
NEXT_SECTION_AFTER_SCOOP = "mode de fonctionnement du projet"
DEDICATED_TEAM_TABLE_HEADERS = ("nom et prenom", "adresse mail", "numero de telephone")


def extract_team_members_from_proposal(proposal: dict[str, Any]) -> list[dict[str, str]]:
    """Normalize engineer-supplied team contacts from the structured proposal payload."""
    raw_members = (
        proposal.get("team_members")
        or proposal.get("dedicated_team")
        or proposal.get("equipe_dediee")
        or []
    )
    if not isinstance(raw_members, list):
        return []

    members: list[dict[str, str]] = []
    for item in raw_members:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("fullName") or item.get("full_name") or ""
        email = item.get("email") or item.get("mail") or item.get("adresse_mail") or ""
        phone = (
            item.get("phone")
            or item.get("telephone")
            or item.get("numero_telephone")
            or item.get("numero_de_telephone")
            or ""
        )
        if any(str(value).strip() for value in (name, email, phone)):
            members.append(
                {
                    "name": str(name).strip(),
                    "email": str(email).strip(),
                    "phone": str(phone).strip(),
                }
            )
    return members


def _insert_paragraph_after(
    paragraph: Any,
    text: str = "",
    *,
    style_name: str | None = None,
) -> Any:
    """Insert a new paragraph immediately after an existing one."""
    from docx.oxml import OxmlElement
    from docx.text.paragraph import Paragraph

    new_p = OxmlElement("w:p")
    paragraph._element.addnext(new_p)
    new_paragraph = Paragraph(new_p, paragraph._parent)
    if style_name:
        try:
            new_paragraph.style = style_name
        except KeyError:
            logger.warning("Paragraph style %r not found; using Normal", style_name)
            new_paragraph.style = "Normal"
    if text:
        new_paragraph.add_run(text)
    return new_paragraph


def _delete_paragraph(paragraph: Any) -> None:
    element = paragraph._element
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)


def _normalize_table_header(value: str) -> str:
    normalized = _normalize_heading(value)
    return (
        normalized.replace("é", "e")
        .replace("è", "e")
        .replace("ô", "o")
        .replace("û", "u")
        .replace("à", "a")
        .replace("ç", "c")
    )


def _find_scoop_heading_paragraph(document: Any) -> Any | None:
    for paragraph in document.paragraphs:
        if _normalize_heading(clean_text(paragraph.text)) == SCOOP_HEADING_KEY:
            return paragraph
    return None


def _resolve_body_paragraph_style(document: Any) -> str:
    """Match body text style used under Mode de fonctionnement du projet."""
    found_section = False
    for paragraph in document.paragraphs:
        normalized = _normalize_heading(clean_text(paragraph.text))
        if normalized == NEXT_SECTION_AFTER_SCOOP:
            found_section = True
            continue
        if not found_section:
            continue
        text = clean_text(paragraph.text)
        if not text:
            continue
        style_name = paragraph.style.name if paragraph.style else "Normal"
        if style_name in {"7", "Normal"}:
            return style_name
    return "7"


def _split_scope_paragraphs(project_scope: str) -> list[str]:
    blocks = re.split(r"\n\s*\n", project_scope.strip())
    paragraphs: list[str] = []
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        if "\n" in block:
            paragraphs.extend(line.strip() for line in block.splitlines() if line.strip())
        else:
            paragraphs.append(block)
    return paragraphs


def _fill_project_scope_section(document: Any, project_scope: str) -> None:
    """Insert generated scope text immediately after the Scoop du projet heading."""
    scope_text = (project_scope or "").strip()
    if not scope_text:
        return

    scoop_paragraph = _find_scoop_heading_paragraph(document)
    if scoop_paragraph is None:
        logger.warning("Scoop du projet heading not found; skipping scope fill")
        return

    body_style = _resolve_body_paragraph_style(document)
    scoop_element = scoop_paragraph._element

    placeholders: list[Any] = []
    collect = False
    for paragraph in document.paragraphs:
        if paragraph._element is scoop_element:
            collect = True
            continue
        if not collect:
            continue
        normalized = _normalize_heading(clean_text(paragraph.text))
        if normalized == NEXT_SECTION_AFTER_SCOOP:
            break
        placeholders.append(paragraph)

    for paragraph in placeholders:
        _delete_paragraph(paragraph)

    anchor = scoop_paragraph
    for text in _split_scope_paragraphs(scope_text):
        anchor = _insert_paragraph_after(anchor, text, style_name=body_style)


def _is_dedicated_team_table(table: Any) -> bool:
    if not table.rows:
        return False
    headers = [_normalize_table_header(clean_text(cell.text)) for cell in table.rows[0].cells]
    if len(headers) < 3:
        return False
    return all(
        any(expected in header for header in headers)
        for expected in DEDICATED_TEAM_TABLE_HEADERS
    )


def _find_dedicated_team_table(document: Any) -> Any | None:
    for table in document.tables:
        if _is_dedicated_team_table(table):
            return table
    return None


def _set_cell_text_preserve_style(cell: Any, value: str) -> None:
    paragraph = cell.paragraphs[0] if cell.paragraphs else cell.add_paragraph()
    if paragraph.runs:
        paragraph.runs[0].text = value
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(value)


def _fill_dedicated_team_table(document: Any, team_members: list[dict[str, str]]) -> None:
    """Fill the Équipe dédiée contact table with engineer-supplied team members."""
    if not team_members:
        # Leave the template's placeholder row untouched when no team was provided.
        return

    table = _find_dedicated_team_table(document)
    if table is None:
        logger.warning("Équipe dédiée table not found; skipping team fill")
        return

    from copy import deepcopy

    template_row = table.rows[1]._tr if len(table.rows) > 1 else None

    while len(table.rows) > 1:
        table._tbl.remove(table.rows[-1]._tr)

    for member in team_members:
        if template_row is not None:
            table._tbl.append(deepcopy(template_row))
            row = table.rows[-1]
        else:
            row = table.add_row()

        values = [member.get("name", ""), member.get("email", ""), member.get("phone", "")]
        for column_index, value in enumerate(values):
            if column_index < len(row.cells):
                _set_cell_text_preserve_style(row.cells[column_index], value)


def fill_proposal_docx(
    proposal: dict[str, Any],
    *,
    output_path: Path | None = None,
    proposal_id: str | None = None,
) -> dict[str, str]:
    """
    Copy the master template and fill Scoop du projet + Équipe dédiée sections.

    Returns filename, absolute file_path, and download_url.
    """
    try:
        from docx import Document
    except ImportError as exc:
        raise ImportError(
            "python-docx is required for DOCX export. Install python-docx first."
        ) from exc

    template_path = ensure_master_template()
    DOCX_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    filename = output_path.name if output_path else f"proposal_{proposal_id or 'draft'}.docx"
    target_path = output_path or (DOCX_STORAGE_DIR / filename)
    shutil.copy2(template_path, target_path)

    document = Document(str(target_path))

    project_scope = str(proposal.get("project_scope") or "").strip()
    if project_scope:
        _fill_project_scope_section(document, project_scope)

    team_members = extract_team_members_from_proposal(proposal)
    _fill_dedicated_team_table(document, team_members)

    document.save(str(target_path))
    logger.info("Proposal DOCX generated at %s", target_path)

    return {
        "filename": target_path.name,
        "file_path": str(target_path.resolve()),
        "download_url": f"/storage/proposals/{target_path.name}",
    }


def generate_proposal_docx(
    proposal: dict[str, Any],
    *,
    proposal_id: str | None = None,
    filename: str | None = None,
) -> dict[str, str]:
    """Public entry point for generating a filled proposal DOCX on disk."""
    output_path = DOCX_STORAGE_DIR / filename if filename else None
    return fill_proposal_docx(
        proposal,
        output_path=output_path,
        proposal_id=proposal_id,
    )
