import unittest
from unittest.mock import AsyncMock, patch

from core.exceptions import AIGenerationError
from services.ai_service import (
    build_engineer_input_from_proposal,
    build_project_scope_user_prompt,
    enrich_proposal_with_project_scope,
    generate_project_scope_section,
)
from services.template_engine import MISSING_INFO_PLACEHOLDER


SAMPLE_CDC = (
    "Client: Banque Régionale\n"
    "Besoin: modernisation du réseau du siège et de 3 agences.\n"
    "Bande passante: non précisée dans le document."
)

SAMPLE_ENGINEER_INPUT = {
    "proposed_solution": "Déploiement d'une architecture hub-and-spoke sécurisée.",
    "client_requirements": "Connectivité inter-sites et accès VPN pour télétravail.",
    "objectives": "Améliorer la résilience et la sécurité périmétrique.",
    "project_deliverables": ["Architecture réseau", "Plan de déploiement"],
    "acceptance_criteria": ["VPN opérationnel", "Pare-feu validé"],
    "design_assumptions": ["Alimentation électrique conforme dans les locaux techniques"],
    "recommendation_notice": "Dimensionnement préliminaire uniquement.",
}

SAMPLE_SCOPE_RESPONSE = (
    "Le client souhaite moderniser son infrastructure réseau.\n\n"
    "Périmètre inclus :\n"
    "- Conception et déploiement du réseau du siège et des agences\n"
    "- Mise en place du VPN inter-sites\n\n"
    "Hors périmètre :\n"
    "- Travaux civils et câblage structuré hors baies existantes\n\n"
    "Hypothèses clés :\n"
    f"- Bande passante WAN : {MISSING_INFO_PLACEHOLDER}\n"
)


class ProjectScopeGenerationTests(unittest.IsolatedAsyncioTestCase):
    def test_build_project_scope_user_prompt_includes_cdc_and_engineer_input(self):
        prompt = build_project_scope_user_prompt(
            SAMPLE_CDC,
            SAMPLE_ENGINEER_INPUT,
            sizing_context={"sizing_confidence": "LOW"},
        )

        self.assertIn(SAMPLE_CDC, prompt)
        self.assertIn("Déploiement d'une architecture hub-and-spoke sécurisée.", prompt)
        self.assertIn("project_deliverables", prompt)
        self.assertIn(MISSING_INFO_PLACEHOLDER, prompt)
        self.assertIn("sizing_confidence", prompt)

    def test_build_engineer_input_from_proposal_extracts_fields(self):
        proposal = {
            "proposed_solution": "Solution SD-WAN",
            "project_deliverables": ["Design"],
            "design_assumptions": ["Redondance électrique disponible"],
        }
        engineer_input = build_engineer_input_from_proposal(proposal)

        self.assertEqual(engineer_input["proposed_solution"], "Solution SD-WAN")
        self.assertEqual(engineer_input["project_deliverables"], ["Design"])

    async def test_generate_project_scope_section_returns_non_empty_string(self):
        mock_client = AsyncMock()
        mock_client.generate_text_response = AsyncMock(return_value=SAMPLE_SCOPE_RESPONSE)

        result = await generate_project_scope_section(
            SAMPLE_CDC,
            SAMPLE_ENGINEER_INPUT,
            sizing_context={"project_classification": "Medium"},
            client=mock_client,
        )

        self.assertTrue(result)
        self.assertIn("Périmètre inclus", result)
        mock_client.generate_text_response.assert_awaited_once()
        call_kwargs = mock_client.generate_text_response.await_args.kwargs
        self.assertIn(SAMPLE_CDC, call_kwargs["user_prompt"])
        self.assertIn("Déploiement d'une architecture hub-and-spoke sécurisée.", call_kwargs["user_prompt"])
        self.assertIn(MISSING_INFO_PLACEHOLDER, call_kwargs["user_prompt"])

    async def test_generate_project_scope_section_missing_info_placeholder_in_output(self):
        mock_client = AsyncMock()
        mock_client.generate_text_response = AsyncMock(return_value=SAMPLE_SCOPE_RESPONSE)

        result = await generate_project_scope_section(
            "Cahier des charges sans détails de bande passante.",
            {"proposed_solution": "Modernisation réseau"},
            client=mock_client,
        )

        self.assertIn(MISSING_INFO_PLACEHOLDER, result)

    async def test_generate_project_scope_section_rejects_empty_cdc(self):
        with self.assertRaises(AIGenerationError):
            await generate_project_scope_section("", SAMPLE_ENGINEER_INPUT)

    async def test_enrich_proposal_with_project_scope_attaches_field(self):
        mock_client = AsyncMock()
        mock_client.generate_text_response = AsyncMock(return_value=SAMPLE_SCOPE_RESPONSE)

        proposal = {
            "title": "Offre réseau",
            "proposed_solution": "Solution SD-WAN",
            "project_deliverables": ["Design"],
        }

        enriched = await enrich_proposal_with_project_scope(
            proposal,
            SAMPLE_CDC,
            client=mock_client,
        )

        self.assertIn("project_scope", enriched)
        self.assertTrue(enriched["project_scope"])
        self.assertEqual(enriched["title"], "Offre réseau")

    async def test_generate_structured_proposal_pipeline_includes_project_scope(self):
        from services.ai_service import generate_structured_proposal

        minimal_proposal = {
            "title": "Demo",
            "client": "Client",
            "date": "2026-07-09",
            "version": "1.0",
            "executive_summary": "Résumé",
            "client_requirements": "Besoins",
            "problem_analysis": "Analyse",
            "objectives": "Objectifs",
            "proposed_solution": "Solution",
            "network_architecture": "Architecture",
            "recommended_hardware": [],
            "technical_recommendations": {
                "equipment": [],
                "recommendation_rationale": "Rationale",
                "alternatives": [],
            },
            "software_stack": [],
            "network_topology": "Topologie",
            "ip_addressing_strategy": "IP",
            "vlan_design": "VLAN",
            "security_architecture": {
                "firewall": "NGFW",
                "vpn": "IPsec",
                "mfa": "MFA",
                "ids_ips": "IPS",
                "backup": "Backup",
                "monitoring": "SNMP",
            },
            "implementation_methodology": ["Phase 1"],
            "project_timeline": [],
            "testing_validation": "Tests",
            "documentation": "Docs",
            "training": "Training",
            "maintenance_support": "Support",
            "risks": ["Risk"],
            "cost_estimation": {"total_estimated_tnd": "100000 TND"},
            "conclusion": "Conclusion",
        }

        class FakeStructuredResult:
            title = "Demo"

            def to_export_dict(self):
                return dict(minimal_proposal)

        mock_structured_client = AsyncMock()
        mock_structured_client.generate_structured_response = AsyncMock(return_value=FakeStructuredResult())
        mock_structured_client.generate_text_response = AsyncMock(return_value=SAMPLE_SCOPE_RESPONSE)

        with patch(
            "services.ai_service.extract_requirements_from_text",
            return_value={"employees": "To Be Confirmed"},
        ), patch(
            "services.ai_service.enrich_proposal_presales_analysis",
            side_effect=lambda proposal, **kwargs: proposal,
        ), patch(
            "services.ai_service.enrich_proposal_recommendations",
            side_effect=lambda proposal: proposal,
        ), patch(
            "services.ai_service.merge_ai_output_with_template",
            side_effect=lambda data: data,
        ):
            result = await generate_structured_proposal(
                SAMPLE_CDC,
                client=mock_structured_client,
            )

        self.assertIn("project_scope", result)
        self.assertIn("Périmètre inclus", result["project_scope"])
        self.assertIn(MISSING_INFO_PLACEHOLDER, result["project_scope"])


if __name__ == "__main__":
    unittest.main()
