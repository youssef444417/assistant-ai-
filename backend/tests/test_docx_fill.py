import tempfile
import unittest
from pathlib import Path

from docx import Document

from services.template_engine import (
    clear_master_template_cache,
    ensure_master_template,
    fill_proposal_docx,
)
from services.template_ingestion_service import clean_text


SAMPLE_PROJECT_SCOPE = (
    "Le client souhaite moderniser son infrastructure réseau pour le siège et trois agences.\n\n"
    "Périmètre inclus :\n"
    "- Conception et déploiement du réseau LAN/WAN\n"
    "- Mise en place du VPN inter-sites\n\n"
    "Hors périmètre :\n"
    "- Travaux civils et câblage structuré hors baies existantes"
)

SAMPLE_TEAM_MEMBERS = [
    {
        "name": "Amira Ben Salah",
        "email": "amira.bensalah@client.tn",
        "phone": "+216 22 111 222",
    },
    {
        "name": "Karim Trabelsi",
        "email": "karim.trabelsi@client.tn",
        "phone": "+216 22 333 444",
    },
]

SECTION_ONE_MARKER = "Prologic Tunisie est une soci"


def _normalize_heading(value: str) -> str:
    import re

    return re.sub(r"\s+", " ", value.strip().lower())


def _find_scoop_heading_index(paragraphs) -> int | None:
    for index, paragraph in enumerate(paragraphs):
        if _normalize_heading(clean_text(paragraph.text)) == "scoop du projet":
            return index
    return None


def _find_dedicated_team_table(document: Document):
    for table in document.tables:
        if not table.rows:
            continue
        headers = [clean_text(cell.text).lower() for cell in table.rows[0].cells]
        if len(headers) >= 3 and "nom et pr" in headers[0] and "adresse mail" in headers[1]:
            return table
    return None


class DocxFillTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_master_template_cache()
        ensure_master_template()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.output_path = Path(self.temp_dir.name) / "filled_proposal.docx"

    def tearDown(self) -> None:
        clear_master_template_cache()
        self.temp_dir.cleanup()

    def test_fill_proposal_docx_writes_scope_and_team_members(self) -> None:
        proposal = {
            "title": "Offre réseau",
            "client": "Banque Test",
            "project_scope": SAMPLE_PROJECT_SCOPE,
            "team_members": SAMPLE_TEAM_MEMBERS,
        }

        result = fill_proposal_docx(proposal, output_path=self.output_path)
        self.assertTrue(self.output_path.is_file())
        self.assertEqual(result["filename"], self.output_path.name)

        document = Document(str(self.output_path))
        full_text = "\n".join(clean_text(paragraph.text) for paragraph in document.paragraphs)
        self.assertIn(SECTION_ONE_MARKER, full_text)

        paragraphs = document.paragraphs
        scoop_index = _find_scoop_heading_index(paragraphs)
        self.assertIsNotNone(scoop_index)

        following_texts = [
            clean_text(paragraph.text)
            for paragraph in paragraphs[scoop_index + 1 : scoop_index + 8]
            if clean_text(paragraph.text)
        ]
        self.assertTrue(following_texts)
        self.assertIn(
            "Le client souhaite moderniser son infrastructure réseau",
            following_texts[0],
        )
        self.assertTrue(any("Périmètre inclus" in text for text in following_texts))
        self.assertTrue(any("VPN inter-sites" in text for text in following_texts))

        team_table = _find_dedicated_team_table(document)
        self.assertIsNotNone(team_table)
        self.assertEqual(len(team_table.rows), 3)

        first_row = [clean_text(cell.text) for cell in team_table.rows[1].cells]
        second_row = [clean_text(cell.text) for cell in team_table.rows[2].cells]

        self.assertEqual(first_row[0], SAMPLE_TEAM_MEMBERS[0]["name"])
        self.assertEqual(first_row[1], SAMPLE_TEAM_MEMBERS[0]["email"])
        self.assertEqual(first_row[2], SAMPLE_TEAM_MEMBERS[0]["phone"])
        self.assertEqual(second_row[0], SAMPLE_TEAM_MEMBERS[1]["name"])
        self.assertEqual(second_row[1], SAMPLE_TEAM_MEMBERS[1]["email"])
        self.assertEqual(second_row[2], SAMPLE_TEAM_MEMBERS[1]["phone"])

    def test_fill_proposal_docx_without_team_members_preserves_empty_rows(self) -> None:
        proposal = {
            "title": "Offre réseau",
            "project_scope": "Contexte projet minimal.",
        }

        fill_proposal_docx(proposal, output_path=self.output_path)
        document = Document(str(self.output_path))
        team_table = _find_dedicated_team_table(document)
        self.assertIsNotNone(team_table)
        self.assertGreater(len(team_table.rows), 1)


if __name__ == "__main__":
    unittest.main()
