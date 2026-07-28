"""
Legacy export service shim.

Delegates PDF generation to services/pdf_export_service.py.
"""

from __future__ import annotations

from services.pdf_export_service import generate_pdf


def export_proposal_pdf(proposal: dict, file_path: str) -> str:
    """Create a professional PDF proposal report from structured proposal JSON."""
    from pathlib import Path

    output_path = Path(file_path)
    result = generate_pdf(proposal, filename=output_path.name, output_dir=output_path.parent)
    return result["file_path"]
