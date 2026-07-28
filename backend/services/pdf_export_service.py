"""
PDF export service for Prologic technical proposals.

Converts structured proposal JSON into enterprise-grade consulting PDF documents
with cover page, table of contents, branded headers, and formatted tables.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from assets.logo_embedded import get_logo_bytes
from services.technical_recommendation_service import normalize_technical_recommendations
from core.exceptions import PDFExportError

logger = logging.getLogger(__name__)

PDF_STORAGE_DIR = Path("storage/pdfs")
STATIC_LOGO_PATH = Path(__file__).resolve().parent.parent / "static" / "logo.png"

PDF_MAIN_SECTIONS: tuple[tuple[str, str], ...] = (
    ("executive_summary", "Executive Summary"),
    ("client_requirements", "Client Requirements"),
    ("problem_analysis", "Problem Analysis"),
    ("objectives", "Objectives"),
    ("proposed_solution", "Proposed Solution"),
    ("network_architecture", "Network Architecture"),
    ("infrastructure_sizing_report", "Infrastructure Sizing Report"),
    ("recommended_hardware", "Smart Bill of Materials"),
    ("technical_recommendations", "Technical Recommendations"),
    ("engineering_notes", "Engineering Notes"),
    ("software_stack", "Software Stack"),
    ("security_architecture", "Security Architecture"),
    ("implementation_methodology", "Implementation Methodology"),
    ("project_timeline", "Project Timeline"),
    ("testing_validation", "Testing & Validation"),
    ("documentation", "Documentation"),
    ("training", "Training"),
    ("maintenance_support", "Maintenance & Support"),
    ("risks", "Risks"),
    ("cost_estimation", "Cost Estimation"),
    ("conclusion", "Conclusion"),
)

LIST_SECTION_KEYS = frozenset({
    "software_stack",
    "implementation_methodology",
    "risks",
})

DICT_SECTION_KEYS = frozenset({
    "security_architecture",
})

TIMELINE_SECTION_KEYS = frozenset({
    "project_timeline",
})

LEGACY_FIELD_ALIASES: tuple[tuple[str, str], ...] = (
    ("network_design", "network_architecture"),
    ("technology_stack", "software_stack"),
    ("implementation_plan", "implementation_methodology"),
    ("security", "security_architecture"),
)

BRAND_PRIMARY = "#0F4C81"
BRAND_DARK = "#0B1F33"
BRAND_ACCENT = "#1E6FA8"
BRAND_MUTED = "#64748B"
BRAND_BODY = "#1E293B"
BRAND_BORDER = "#CBD5E1"
BRAND_ROW_ALT = "#F8FAFC"
BRAND_COVER_BG = "#F8FAFC"
BRAND_TABLE_HEADER_BG = "#E8EDF2"
BRAND_TABLE_HEADER_TEXT = "#1E293B"

REPORTLAB_AVAILABLE = False
REPORTLAB_IMPORT_ERROR: str | None = None
REPORTLAB_VERSION: str | None = None

try:
    import reportlab
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas as _reportlab_canvas  # noqa: F401 — availability check
    from reportlab.platypus import (
        HRFlowable,
        Image,
        ListFlowable,
        ListItem,
        NextPageTemplate,
        PageBreak,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )
    from reportlab.platypus.doctemplate import BaseDocTemplate, PageTemplate
    from reportlab.platypus.frames import Frame
    from reportlab.platypus.tableofcontents import TableOfContents

    REPORTLAB_AVAILABLE = True
    REPORTLAB_VERSION = getattr(reportlab, "Version", "unknown")
except ImportError as exc:
    REPORTLAB_IMPORT_ERROR = str(exc)


def is_reportlab_available() -> bool:
    """Return True when reportlab is installed and usable in the active interpreter."""
    if REPORTLAB_AVAILABLE:
        return True

    # Re-check at runtime in case reportlab was installed after module import.
    try:
        import reportlab  # noqa: F401
        from reportlab.pdfgen import canvas  # noqa: F401
    except ImportError:
        return False

    return True


def ensure_reportlab_available() -> None:
    """Raise a clear error when reportlab is not installed in the active Python environment."""
    if is_reportlab_available():
        return

    import sys

    message = (
        "reportlab is not installed in the current Python environment. "
        f"Interpreter: {sys.executable}. "
        "Install with: python -m pip install reportlab"
    )
    if REPORTLAB_IMPORT_ERROR:
        message = f"{message} (import error: {REPORTLAB_IMPORT_ERROR})"

    logger.error(
        "ReportLab unavailable (executable=%s, import_error=%s)",
        sys.executable,
        REPORTLAB_IMPORT_ERROR,
    )
    raise PDFExportError(message)


def load_logo_bytes() -> bytes:
    """Load the official Prologic logo bytes from embedded base64 (no local paths)."""
    try:
        return get_logo_bytes()
    except Exception as exc:
        logger.warning("Embedded logo unavailable, falling back to static/logo.png: %s", exc)
        if STATIC_LOGO_PATH.is_file():
            return STATIC_LOGO_PATH.read_bytes()
        raise PDFExportError("Prologic logo asset is missing from the backend bundle.") from exc


def normalize_proposal(proposal: dict[str, Any]) -> dict[str, Any]:
    """Normalize proposal keys and nested payloads from different API versions."""
    data = proposal.get("proposal") if isinstance(proposal.get("proposal"), dict) else proposal
    if not isinstance(data, dict):
        raise PDFExportError("Proposal JSON must be an object.")

    normalized = dict(data)

    for legacy_key, modern_key in LEGACY_FIELD_ALIASES:
        if not normalized.get(modern_key) and normalized.get(legacy_key):
            normalized[modern_key] = normalized[legacy_key]

    if not normalized.get("cost_estimation") and normalized.get("cost_estimation_tnd") is not None:
        cost_value = normalized.get("cost_estimation_tnd")
        if isinstance(cost_value, (int, float)):
            normalized["cost_estimation"] = f"{cost_value:,.0f} TND"
        else:
            normalized["cost_estimation"] = str(cost_value)

    if normalized.get("presales_analysis") and not normalized.get("infrastructure_sizing_report"):
        try:
            from services.infrastructure_sizing_service import enrich_infrastructure_sizing

            normalized = enrich_infrastructure_sizing(normalized)
        except Exception:
            logger.exception("Infrastructure sizing enrichment skipped during PDF normalize")

    return normalized


def _escape_text(value: Any) -> str:
    """Escape text for safe use inside ReportLab Paragraph markup."""
    return escape(str(value)).replace("\n", "<br/>")


def _format_label(key: str) -> str:
    """Convert snake_case keys into readable table labels."""
    return str(key).replace("_", " ").strip().title()


def _split_text_paragraphs(value: Any) -> list[str]:
    """Split long text into paragraph chunks for justified rendering."""
    if value is None or value == "":
        return []

    if isinstance(value, dict):
        return [f"{_format_label(str(key))}: {val}" for key, val in value.items() if str(val).strip()]

    text = str(value).strip()
    if not text:
        return []

    chunks = [chunk.strip() for chunk in re.split(r"\n\s*\n", text) if chunk.strip()]
    return chunks or [text]


def _coerce_list_items(value: Any) -> list[str]:
    """Normalize section values into a clean list of bullet items."""
    if value is None or value == "":
        return []

    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    if isinstance(value, dict):
        return [f"{_format_label(str(key))}: {val}" for key, val in value.items() if str(val).strip()]

    text = str(value).strip()
    if not text:
        return []

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) > 1:
        return [re.sub(r"^[-•*]\s+", "", line) for line in lines]

    return [text]


def _section_has_content(proposal: dict[str, Any], key: str) -> bool:
    """Return True when a section key contains renderable content."""
    value = proposal.get(key)
    if value is None or value == "":
        return False
    if isinstance(value, (list, dict)):
        return len(value) > 0
    return True


class _ProposalStyles:
    """Centralized ReportLab paragraph styles for the consulting template."""

    def __init__(self) -> None:
        base = getSampleStyleSheet()

        self.cover_company = ParagraphStyle(
            name="CoverCompany",
            parent=base["Normal"],
            alignment=TA_CENTER,
            fontName="Helvetica-Bold",
            fontSize=14,
            leading=18,
            textColor=colors.HexColor(BRAND_PRIMARY),
            spaceBefore=0.6 * cm,
            spaceAfter=0.25 * cm,
        )
        self.cover_title = ParagraphStyle(
            name="CoverTitle",
            parent=base["Title"],
            alignment=TA_CENTER,
            fontName="Helvetica-Bold",
            fontSize=26,
            leading=30,
            textColor=colors.HexColor(BRAND_DARK),
            spaceBefore=0.4 * cm,
            spaceAfter=0.3 * cm,
        )
        self.cover_doc_type = ParagraphStyle(
            name="CoverDocType",
            parent=base["Normal"],
            alignment=TA_CENTER,
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=colors.HexColor(BRAND_PRIMARY),
            spaceAfter=0.35 * cm,
            letterSpacing=1.5,
        )
        self.cover_client = ParagraphStyle(
            name="CoverClient",
            parent=base["Normal"],
            alignment=TA_CENTER,
            fontName="Helvetica",
            fontSize=13,
            leading=16,
            textColor=colors.HexColor(BRAND_MUTED),
            spaceAfter=0.15 * cm,
        )
        self.cover_meta = ParagraphStyle(
            name="CoverMeta",
            parent=base["Normal"],
            alignment=TA_CENTER,
            fontName="Helvetica",
            fontSize=11,
            leading=14,
            textColor=colors.HexColor(BRAND_BODY),
            spaceAfter=0.12 * cm,
        )
        self.confidential = ParagraphStyle(
            name="ConfidentialLabel",
            parent=base["Normal"],
            alignment=TA_CENTER,
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=12,
            textColor=colors.HexColor(BRAND_PRIMARY),
            spaceBefore=0.8 * cm,
            spaceAfter=0,
            letterSpacing=1.2,
        )
        self.toc_title = ParagraphStyle(
            name="TocTitle",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=22,
            textColor=colors.HexColor(BRAND_PRIMARY),
            spaceBefore=0.2 * cm,
            spaceAfter=0.45 * cm,
        )
        self.section = ParagraphStyle(
            name="SectionHeading",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=colors.HexColor(BRAND_PRIMARY),
            spaceBefore=0.65 * cm,
            spaceAfter=0.32 * cm,
        )
        self.body = ParagraphStyle(
            name="SectionBody",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=10.5,
            leading=16,
            alignment=TA_JUSTIFY,
            textColor=colors.HexColor(BRAND_BODY),
            spaceBefore=0.08 * cm,
            spaceAfter=0.22 * cm,
        )
        self.bullet = ParagraphStyle(
            name="BulletBody",
            parent=self.body,
            alignment=TA_LEFT,
            leftIndent=14,
            bulletIndent=0,
            spaceAfter=0.1 * cm,
        )
        self.table_header = ParagraphStyle(
            name="TableHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=12,
            textColor=colors.HexColor(BRAND_TABLE_HEADER_TEXT),
        )
        self.table_cell = ParagraphStyle(
            name="TableCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=13,
            textColor=colors.HexColor(BRAND_BODY),
        )
        self.toc_entry = ParagraphStyle(
            name="TocEntry",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=11,
            leading=16,
            leftIndent=12,
            textColor=colors.HexColor(BRAND_BODY),
            spaceAfter=6,
        )
        self.signature_label = ParagraphStyle(
            name="SignatureLabel",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            textColor=colors.HexColor(BRAND_PRIMARY),
            spaceBefore=0.15 * cm,
            spaceAfter=0.08 * cm,
        )
        self.signature_line = ParagraphStyle(
            name="SignatureLine",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=colors.HexColor(BRAND_BODY),
            spaceAfter=0.12 * cm,
        )


class _ConsultingDocTemplate(BaseDocTemplate):
    """ReportLab document template with cover page, TOC, header logo, and footer."""

    def __init__(
        self,
        filename: str,
        logo_bytes: bytes,
        styles: _ProposalStyles,
        *,
        proposal_title: str = "Technical Proposal",
        **kwargs: Any,
    ) -> None:
        self.logo_bytes = logo_bytes
        self.logo_reader = ImageReader(BytesIO(logo_bytes))
        self.styles = styles
        self.proposal_title = proposal_title
        self._total_pages = 0
        self.toc = TableOfContents()
        self.toc.dotsMinLevel = 0
        self.toc.levelStyles = [
            ParagraphStyle(
                name="TOCLevel0",
                parent=styles.toc_entry,
                fontName="Helvetica",
                fontSize=11,
                leftIndent=0,
                firstLineIndent=0,
                spaceBefore=4,
                leading=16,
                textColor=colors.HexColor(BRAND_BODY),
            )
        ]

        BaseDocTemplate.__init__(self, filename, **kwargs)

        cover_frame = Frame(
            self.leftMargin,
            self.bottomMargin,
            self.width,
            self.height,
            id="cover",
        )
        content_frame = Frame(
            self.leftMargin,
            self.bottomMargin,
            self.width,
            self.height - 1.35 * cm,
            topPadding=1.15 * cm,
            id="content",
        )

        self.addPageTemplates([
            PageTemplate(id="cover", frames=[cover_frame], onPage=self._draw_cover_page),
            PageTemplate(id="content", frames=[content_frame], onPage=self._draw_content_page),
        ])

    def handle_pageEnd(self) -> None:
        """Track total page count for 'Page X of Y' footers after multiBuild."""
        self._total_pages = max(self._total_pages, self.page)
        super().handle_pageEnd()

    def _footer_page_label(self, doc: Any) -> str:
        total = getattr(doc, "_pageNumber", 0) or self._total_pages or doc.page
        if total < doc.page:
            total = doc.page
        return f"Page {doc.page} of {total}"

    def _draw_cover_page(self, canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFillColor(colors.HexColor(BRAND_COVER_BG))
        canvas.rect(0, 0, A4[0], A4[1], fill=1, stroke=0)

        if self.logo_bytes:
            canvas.drawImage(
                self.logo_reader,
                2 * cm,
                A4[1] - 3.2 * cm,
                width=4.5 * cm,
                height=1.35 * cm,
                preserveAspectRatio=True,
                mask="auto",
            )

        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(colors.HexColor(BRAND_PRIMARY))
        canvas.drawRightString(A4[0] - 2 * cm, A4[1] - 2.2 * cm, "CONFIDENTIAL")

        canvas.setStrokeColor(colors.HexColor(BRAND_BORDER))
        canvas.setLineWidth(0.75)
        canvas.line(2 * cm, 2.4 * cm, A4[0] - 2 * cm, 2.4 * cm)

        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(colors.HexColor(BRAND_PRIMARY))
        canvas.drawCentredString(A4[0] / 2, 1.75 * cm, "CONFIDENTIAL")
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor(BRAND_MUTED))
        canvas.drawCentredString(A4[0] / 2, 1.35 * cm, "Prologic Tunisia — Official Document")
        canvas.restoreState()

    def _draw_content_page(self, canvas: Any, doc: Any) -> None:
        canvas.saveState()
        page_top = A4[1] - 1.5 * cm

        if self.logo_bytes:
            canvas.drawImage(
                self.logo_reader,
                2 * cm,
                page_top,
                width=2.8 * cm,
                height=0.85 * cm,
                preserveAspectRatio=True,
                mask="auto",
            )

        title_text = self.proposal_title
        if len(title_text) > 52:
            title_text = f"{title_text[:49]}..."
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(colors.HexColor(BRAND_PRIMARY))
        canvas.drawRightString(A4[0] - 2 * cm, page_top + 0.35 * cm, title_text.upper())
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor(BRAND_MUTED))
        canvas.drawRightString(A4[0] - 2 * cm, page_top + 0.05 * cm, "Prologic Tunisia — Technical Proposal")

        canvas.setStrokeColor(colors.HexColor(BRAND_PRIMARY))
        canvas.setLineWidth(1.2)
        canvas.line(2 * cm, page_top - 0.15 * cm, A4[0] - 2 * cm, page_top - 0.15 * cm)

        canvas.setStrokeColor(colors.HexColor(BRAND_BORDER))
        canvas.setLineWidth(0.5)
        canvas.line(2 * cm, 1.85 * cm, A4[0] - 2 * cm, 1.85 * cm)

        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(colors.HexColor(BRAND_PRIMARY))
        canvas.drawString(2 * cm, 1.35 * cm, "Prologic Tunisia")
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor(BRAND_MUTED))
        canvas.drawCentredString(A4[0] / 2, 1.35 * cm, "Confidential")
        canvas.drawRightString(A4[0] - 2 * cm, 1.35 * cm, self._footer_page_label(doc))
        canvas.restoreState()

    def afterFlowable(self, flowable: Any) -> None:
        """Register numbered section headings in the table of contents."""
        toc_entry = getattr(flowable, "_toc_entry", None)
        if toc_entry:
            level, text = toc_entry
            self.notify("TOCEntry", (level, text, self.page))


def _build_logo_image(logo_bytes: bytes, *, width: float, height: float) -> Any:
    """Build a centered ReportLab logo flowable from embedded PNG bytes."""
    logo = Image(BytesIO(logo_bytes), width=width, height=height, kind="proportional")
    logo.hAlign = "CENTER"
    return logo


def _table_style(num_rows: int) -> TableStyle:
    """Shared consulting-style table formatting with gray header row."""
    style_commands: list[tuple[Any, ...]] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(BRAND_TABLE_HEADER_BG)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(BRAND_TABLE_HEADER_TEXT)),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, colors.HexColor(BRAND_PRIMARY)),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BRAND_BORDER)),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(BRAND_ROW_ALT)]),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]

    if num_rows > 1:
        style_commands.append(("FONTNAME", (0, num_rows - 1), (-1, num_rows - 1), "Helvetica-Bold"))

    return TableStyle(style_commands)


def _build_cost_table(cost_value: Any, styles: _ProposalStyles) -> Table:
    """Build a Category | Estimate table for the Cost Estimation section."""
    rows: list[list[Any]] = [
        [
            Paragraph("Category", styles.table_header),
            Paragraph("Estimate", styles.table_header),
        ]
    ]

    if isinstance(cost_value, dict):
        for key, val in cost_value.items():
            rows.append([
                Paragraph(_escape_text(_format_label(str(key))), styles.table_cell),
                Paragraph(_escape_text(val), styles.table_cell),
            ])
    elif isinstance(cost_value, list):
        for item in cost_value:
            if isinstance(item, dict):
                label = item.get("label") or item.get("item") or item.get("category") or "Cost item"
                amount = item.get("amount") or item.get("value") or ""
                rows.append([
                    Paragraph(_escape_text(label), styles.table_cell),
                    Paragraph(_escape_text(amount), styles.table_cell),
                ])
            else:
                rows.append([
                    Paragraph("Cost item", styles.table_cell),
                    Paragraph(_escape_text(item), styles.table_cell),
                ])
    else:
        text = str(cost_value)
        match = re.search(r"([\d\s.,]+)", text)
        amount = match.group(1).strip() if match else text
        label = "Estimated project cost" if "tnd" in text.lower() else "Total estimation"
        rows.append([
            Paragraph(_escape_text(label), styles.table_cell),
            Paragraph(_escape_text(amount), styles.table_cell),
        ])

    table = Table(rows, colWidths=[9.5 * cm, 6.5 * cm], hAlign="LEFT", repeatRows=1)
    table.setStyle(_table_style(len(rows)))
    return table


def _build_sizing_report_table(report: dict[str, Any], styles: _ProposalStyles) -> Table:
    """Build key-value table for Infrastructure Sizing Report."""
    label_map = {
        "employees": "Employees",
        "branches": "Branches",
        "estimated_network_ports": "Estimated Network Ports",
        "estimated_poe_ports": "Estimated PoE Ports",
        "estimated_access_switches": "Estimated Access Switches",
        "estimated_core_switches": "Estimated Core Switches",
        "estimated_wireless_aps": "Estimated Wireless APs",
        "estimated_ups": "Estimated UPS",
        "estimated_fiber_links": "Estimated Fiber Links",
        "estimated_network_devices": "Estimated Network Devices",
        "firewall_mode": "Firewall Mode",
        "internet_redundancy": "Internet Redundancy",
        "sizing_confidence": "Sizing Confidence",
        "project_complexity": "Project Complexity",
    }
    rows: list[list[Any]] = [
        [
            Paragraph("Metric", styles.table_header),
            Paragraph("Value", styles.table_header),
        ]
    ]
    for key, label in label_map.items():
        value = report.get(key)
        if value is None or value == "":
            continue
        rows.append([
            Paragraph(_escape_text(label), styles.table_cell),
            Paragraph(_escape_text(value), styles.table_cell),
        ])

    table = Table(rows, colWidths=[7.0 * cm, 9.0 * cm], hAlign="LEFT", repeatRows=1)
    table.setStyle(_table_style(len(rows)))
    return table


def _build_hardware_table(items: list[dict[str, Any]], styles: _ProposalStyles) -> Table:
    """Build a Category | Product | Qty | Confidence | Notes table for hardware recommendations."""
    rows: list[list[Any]] = [
        [
            Paragraph("Category", styles.table_header),
            Paragraph("Product / Model", styles.table_header),
            Paragraph("Est. Qty", styles.table_header),
            Paragraph("Confidence", styles.table_header),
            Paragraph("Engineering Justification", styles.table_header),
        ]
    ]

    for item in items:
        if not isinstance(item, dict):
            rows.append([
                Paragraph("Hardware", styles.table_cell),
                Paragraph(_escape_text(item), styles.table_cell),
                Paragraph("—", styles.table_cell),
                Paragraph("—", styles.table_cell),
                Paragraph("", styles.table_cell),
            ])
            continue

        rows.append([
            Paragraph(_escape_text(item.get("category") or "Item"), styles.table_cell),
            Paragraph(_escape_text(item.get("product") or item.get("recommended_product") or ""), styles.table_cell),
            Paragraph(_escape_text(item.get("qty") or item.get("quantity") or "—"), styles.table_cell),
            Paragraph(_escape_text(item.get("confidence") or "—"), styles.table_cell),
            Paragraph(_escape_text(item.get("rationale") or item.get("justification") or item.get("notes") or ""), styles.table_cell),
        ])

    table = Table(rows, colWidths=[2.6 * cm, 4.2 * cm, 1.6 * cm, 1.8 * cm, 5.8 * cm], hAlign="LEFT", repeatRows=1)
    table.setStyle(_table_style(len(rows)))
    return table


def _build_technical_equipment_table(items: list[dict[str, Any]], styles: _ProposalStyles) -> Table:
    """Build Category | Recommended Product | Est. Qty | Confidence | Justification table."""
    rows: list[list[Any]] = [
        [
            Paragraph("Category", styles.table_header),
            Paragraph("Recommended Product", styles.table_header),
            Paragraph("Est. Qty", styles.table_header),
            Paragraph("Confidence", styles.table_header),
            Paragraph("Engineering Justification", styles.table_header),
        ]
    ]

    for item in items:
        rows.append([
            Paragraph(_escape_text(item.get("category") or "Item"), styles.table_cell),
            Paragraph(_escape_text(item.get("recommended_product") or ""), styles.table_cell),
            Paragraph(_escape_text(item.get("qty") or ""), styles.table_cell),
            Paragraph(_escape_text(item.get("confidence") or "—"), styles.table_cell),
            Paragraph(_escape_text(item.get("justification") or ""), styles.table_cell),
        ])

    table = Table(rows, colWidths=[2.6 * cm, 4.0 * cm, 1.5 * cm, 1.8 * cm, 5.9 * cm], hAlign="LEFT", repeatRows=1)
    table.setStyle(_table_style(len(rows)))
    return table


def _build_technical_alternatives_table(items: list[dict[str, Any]], styles: _ProposalStyles) -> Table:
    """Build Primary | Alternative | Reason table."""
    rows: list[list[Any]] = [
        [
            Paragraph("Primary", styles.table_header),
            Paragraph("Alternative", styles.table_header),
            Paragraph("Reason", styles.table_header),
        ]
    ]

    for item in items:
        rows.append([
            Paragraph(_escape_text(item.get("primary") or ""), styles.table_cell),
            Paragraph(_escape_text(item.get("alternative") or ""), styles.table_cell),
            Paragraph(_escape_text(item.get("reason") or ""), styles.table_cell),
        ])

    table = Table(rows, colWidths=[5.0 * cm, 5.0 * cm, 6.0 * cm], hAlign="LEFT", repeatRows=1)
    table.setStyle(_table_style(len(rows)))
    return table


def _build_technical_recommendations_section(value: Any, styles: _ProposalStyles) -> list[Any]:
    """Render Technical Recommendations: equipment table, rationale, alternatives table."""
    normalized = normalize_technical_recommendations(value)
    flowables: list[Any] = []

    equipment = normalized.get("equipment") or []
    if equipment:
        flowables.append(_build_technical_equipment_table(equipment, styles))
        flowables.append(Spacer(1, 0.25 * cm))

    rationale = normalized.get("recommendation_rationale") or ""
    if rationale:
        flowables.append(Paragraph("Recommendation Rationale", styles.section))
        for paragraph in _split_text_paragraphs(rationale):
            flowables.append(Paragraph(_escape_text(paragraph), styles.body))
        flowables.append(Spacer(1, 0.2 * cm))

    alternatives = normalized.get("alternatives") or []
    if alternatives:
        flowables.append(Paragraph("Alternatives", styles.section))
        flowables.append(Spacer(1, 0.1 * cm))
        flowables.append(_build_technical_alternatives_table(alternatives, styles))
        flowables.append(Spacer(1, 0.15 * cm))

    return flowables


def _build_timeline_table(phases: list[Any], styles: _ProposalStyles) -> Table:
    """Build a Phase | Duration | Activities table for project timeline."""
    rows: list[list[Any]] = [
        [
            Paragraph("Phase", styles.table_header),
            Paragraph("Duration", styles.table_header),
            Paragraph("Key Activities", styles.table_header),
        ]
    ]

    for phase in phases:
        if isinstance(phase, dict):
            rows.append([
                Paragraph(_escape_text(phase.get("phase") or "Phase"), styles.table_cell),
                Paragraph(_escape_text(phase.get("duration") or ""), styles.table_cell),
                Paragraph(_escape_text(phase.get("activities") or ""), styles.table_cell),
            ])
        else:
            rows.append([
                Paragraph(_escape_text(phase), styles.table_cell),
                Paragraph("", styles.table_cell),
                Paragraph("", styles.table_cell),
            ])

    table = Table(rows, colWidths=[4.2 * cm, 3.2 * cm, 8.6 * cm], hAlign="LEFT", repeatRows=1)
    table.setStyle(_table_style(len(rows)))
    return table


def _build_bullet_list(items: list[str], styles: _ProposalStyles) -> ListFlowable:
    """Render a section list with proper Platypus bullet formatting."""
    list_items = [
        ListItem(Paragraph(_escape_text(item), styles.bullet), leftIndent=12)
        for item in items
    ]
    return ListFlowable(
        list_items,
        bulletType="bullet",
        start="•",
        leftIndent=18,
        bulletFontName="Helvetica",
        bulletFontSize=10,
        bulletOffsetY=0,
        spaceBefore=0.05 * cm,
        spaceAfter=0.15 * cm,
    )


def _build_dict_table(value: dict[str, Any], styles: _ProposalStyles) -> Table:
    """Render a dict section as a consulting two-column table."""
    rows: list[list[Any]] = [
        [
            Paragraph("Item", styles.table_header),
            Paragraph("Description", styles.table_header),
        ]
    ]
    for key, val in value.items():
        if not str(val).strip():
            continue
        rows.append([
            Paragraph(_escape_text(_format_label(str(key))), styles.table_cell),
            Paragraph(_escape_text(val), styles.table_cell),
        ])

    if len(rows) == 1:
        return None

    table = Table(rows, colWidths=[4.5 * cm, 11.5 * cm], hAlign="LEFT", repeatRows=1)
    table.setStyle(_table_style(len(rows)))
    return table


def _build_dict_section(value: dict[str, Any], styles: _ProposalStyles) -> list[Any]:
    """Render a dict section as a professional table."""
    if not value:
        return []
    table = _build_dict_table(value, styles)
    if table is None:
        items = [
            f"{_format_label(str(key))}: {val}"
            for key, val in value.items()
            if str(val).strip()
        ]
        if not items:
            return []
        return [_build_bullet_list(items, styles)]
    return [table, Spacer(1, 0.15 * cm)]


def _build_section_heading(number: int, label: str, styles: _ProposalStyles) -> list[Any]:
    """Create a numbered section heading with accent rule, registered for the TOC."""
    heading = Paragraph(f"{number}. {label.upper()}", styles.section)
    heading._toc_entry = (0, f"{number}. {label}")
    return [
        Spacer(1, 0.15 * cm),
        HRFlowable(
            width="100%",
            thickness=2,
            color=colors.HexColor(BRAND_PRIMARY),
            spaceBefore=0.1 * cm,
            spaceAfter=0.12 * cm,
        ),
        heading,
    ]


def _build_signature_section(styles: _ProposalStyles) -> list[Any]:
    """Build consulting-style signature and acceptance block."""
    doc_date = datetime.now(UTC).strftime("%d %B %Y")
    sig_data = [
        [
            Paragraph("Prepared by", styles.signature_label),
            Paragraph("Accepted by", styles.signature_label),
        ],
        [
            Paragraph("Prologic Tunisia", styles.signature_line),
            Paragraph("Client Representative", styles.signature_line),
        ],
        [
            Paragraph("Name: _______________________________", styles.signature_line),
            Paragraph("Name: _______________________________", styles.signature_line),
        ],
        [
            Paragraph("Title: Senior Presales Engineer", styles.signature_line),
            Paragraph("Title: _______________________________", styles.signature_line),
        ],
        [
            Paragraph(f"Date: {doc_date}", styles.signature_line),
            Paragraph("Date: _______________________________", styles.signature_line),
        ],
    ]
    sig_table = Table(sig_data, colWidths=[8 * cm, 8 * cm], hAlign="LEFT")
    sig_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("BOX", (0, 0), (0, -1), 0.5, colors.HexColor(BRAND_BORDER)),
            ("BOX", (1, 0), (1, -1), 0.5, colors.HexColor(BRAND_BORDER)),
            ("LINEABOVE", (0, 0), (-1, 0), 1.5, colors.HexColor(BRAND_PRIMARY)),
        ])
    )

    return [
        PageBreak(),
        HRFlowable(
            width="100%",
            thickness=2,
            color=colors.HexColor(BRAND_PRIMARY),
            spaceBefore=0.2 * cm,
            spaceAfter=0.15 * cm,
        ),
        Paragraph("SIGNATURE &amp; ACCEPTANCE", styles.section),
        Spacer(1, 0.15 * cm),
        Paragraph(
            "By signing below, both parties acknowledge review of this technical proposal "
            "and agree to proceed according to the terms, scope, and conditions described herein.",
            styles.body,
        ),
        Spacer(1, 0.35 * cm),
        sig_table,
        Spacer(1, 0.35 * cm),
        Paragraph(
            "Prologic Tunisia — IT Consulting Division. This document is confidential and intended "
            "solely for the addressee.",
            styles.body,
        ),
    ]


def _build_section_content(key: str, value: Any, styles: _ProposalStyles) -> list[Any]:
    """Build flowables for a single proposal section."""
    flowables: list[Any] = []

    if key == "cost_estimation":
        flowables.append(_build_cost_table(value, styles))
        flowables.append(Spacer(1, 0.15 * cm))
        return flowables

    if key == "infrastructure_sizing_report" and isinstance(value, dict):
        flowables.append(_build_sizing_report_table(value, styles))
        flowables.append(Spacer(1, 0.15 * cm))
        return flowables

    if key == "engineering_notes":
        items = _coerce_list_items(value)
        if items:
            flowables.append(_build_bullet_list(items, styles))
        return flowables

    if key == "technical_recommendations":
        flowables.extend(_build_technical_recommendations_section(value, styles))
        return flowables

    if key == "recommended_hardware" and isinstance(value, list):
        dict_items = [item for item in value if isinstance(item, dict)]
        if dict_items:
            flowables.append(_build_hardware_table(dict_items, styles))
            flowables.append(Spacer(1, 0.15 * cm))
            return flowables

    if key in TIMELINE_SECTION_KEYS and isinstance(value, list):
        dict_phases = [item for item in value if isinstance(item, dict)]
        if dict_phases:
            flowables.append(_build_timeline_table(dict_phases, styles))
            flowables.append(Spacer(1, 0.15 * cm))
            return flowables

    if key in DICT_SECTION_KEYS and isinstance(value, dict):
        flowables.extend(_build_dict_section(value, styles))
        return flowables

    if key in LIST_SECTION_KEYS or isinstance(value, list):
        items = _coerce_list_items(value)
        if items:
            flowables.append(_build_bullet_list(items, styles))
        return flowables

    paragraphs = _split_text_paragraphs(value)
    for paragraph in paragraphs:
        flowables.append(Paragraph(_escape_text(paragraph), styles.body))

    return flowables


def _build_cover_story(proposal: dict[str, Any], styles: _ProposalStyles, logo_bytes: bytes) -> list[Any]:
    """Build the branded cover page flowables (logo drawn on canvas upper-left)."""
    title = proposal.get("title") or "Technical Proposal"
    client = proposal.get("client") or "Client"
    doc_date = proposal.get("date") or datetime.now(UTC).strftime("%d %B %Y")
    version = proposal.get("version") or "1.0"
    workflow_status = proposal.get("status") or proposal.get("workflow_status") or "Draft"

    story: list[Any] = [
        Spacer(1, 4.2 * cm),
        Paragraph("Prologic Tunisia", styles.cover_company),
        Paragraph("TECHNICAL PROPOSAL", styles.cover_doc_type),
        Paragraph(_escape_text(title), styles.cover_title),
        HRFlowable(
            width="55%",
            thickness=1.2,
            color=colors.HexColor(BRAND_PRIMARY),
            spaceBefore=0.3 * cm,
            spaceAfter=0.45 * cm,
        ),
        Paragraph(f"Client: {_escape_text(client)}", styles.cover_client),
        Paragraph(f"Date: {_escape_text(doc_date)}", styles.cover_meta),
        Paragraph(f"Version: {_escape_text(version)}", styles.cover_meta),
        Paragraph(f"Proposal Status: {_escape_text(workflow_status)}", styles.cover_meta),
        Spacer(1, 0.6 * cm),
        Paragraph("CONFIDENTIAL", styles.confidential),
    ]
    return story


def _build_pdf_story(
    proposal: dict[str, Any],
    *,
    doc: _ConsultingDocTemplate,
    styles: _ProposalStyles,
    logo_bytes: bytes,
) -> list[Any]:
    """Build the full ReportLab story: cover, TOC, and main consulting sections."""
    story: list[Any] = []
    story.extend(_build_cover_story(proposal, styles, logo_bytes))

    story.append(NextPageTemplate("content"))
    story.append(PageBreak())
    story.append(HRFlowable(
        width="100%",
        thickness=2,
        color=colors.HexColor(BRAND_PRIMARY),
        spaceAfter=0.2 * cm,
    ))
    story.append(Paragraph("TABLE OF CONTENTS", styles.toc_title))
    story.append(Spacer(1, 0.25 * cm))
    story.append(doc.toc)
    story.append(PageBreak())

    section_number = 0
    for key, label in PDF_MAIN_SECTIONS:
        if not _section_has_content(proposal, key):
            continue

        section_number += 1
        value = proposal.get(key)
        story.extend(_build_section_heading(section_number, label, styles))
        story.extend(_build_section_content(key, value, styles))
        story.append(Spacer(1, 0.3 * cm))

    story.extend(_build_signature_section(styles))

    return story


def generate_pdf(
    proposal: dict[str, Any],
    *,
    filename: str | None = None,
    output_dir: Path | None = None,
) -> dict[str, str]:
    """
    Generate a professional consulting PDF from structured proposal JSON.

    Returns:
        Dictionary with filename, file_path, and download_url.
    """
    ensure_reportlab_available()

    normalized = normalize_proposal(proposal)
    logo_bytes = load_logo_bytes()
    target_dir = output_dir or PDF_STORAGE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    output_name = filename or f"proposal_{int(time.time())}.pdf"
    file_path = target_dir / output_name
    styles = _ProposalStyles()

    try:
        document = _ConsultingDocTemplate(
            str(file_path),
            logo_bytes,
            styles,
            proposal_title=str(normalized.get("title") or "Prologic Technical Proposal"),
            pagesize=A4,
            rightMargin=2.0 * cm,
            leftMargin=2.0 * cm,
            topMargin=1.85 * cm,
            bottomMargin=2.4 * cm,
            title=str(normalized.get("title") or "Prologic Technical Proposal"),
            author="Prologic Tunisia",
        )
        story = _build_pdf_story(
            normalized,
            doc=document,
            styles=styles,
            logo_bytes=logo_bytes,
        )
        document.multiBuild(story)
    except PDFExportError:
        raise
    except Exception as exc:
        logger.exception("Failed to generate PDF at %s", file_path)
        if file_path.exists():
            file_path.unlink(missing_ok=True)
        raise PDFExportError(f"PDF generation failed: {exc}") from exc

    if not file_path.is_file() or file_path.stat().st_size == 0:
        raise PDFExportError("PDF generation failed: output file was not created.")

    download_url = f"/storage/pdfs/{output_name}"
    logger.info("PDF generated successfully: %s", file_path)

    return {
        "filename": output_name,
        "file_path": str(file_path.resolve()),
        "download_url": download_url,
    }
