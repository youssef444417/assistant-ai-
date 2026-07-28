import unittest

from pydantic import ValidationError

from core.ai_proposal_normalizer import (
    normalize_structured_proposal_payload,
    prepare_structured_proposal_payload,
    validate_proposal_json_structure,
)
from core.exceptions import AIGenerationError
from schemas.proposal import StructuredProposal


SAMPLE_AI_PAYLOAD = {
    "title": "Network Upgrade",
    "client": "Test Company",
    "presales_analysis": {"employees": 120, "branches": 2},
    "project_classification": "Medium",
    "design_assumptions": ["Standard office layout"],
    "executive_summary": "Summary text",
    "client_requirements": "Requirements text",
    "problem_analysis": "Problem text",
    "objectives": [
        "Deploy a secure firewall solution.",
        "Provide robust Wi-Fi access.",
    ],
    "proposed_solution": "Solution text",
    "network_architecture": "Architecture text",
    "recommended_hardware": [],
    "technical_recommendations": {
        "equipment": [],
        "recommendation_rationale": "Sized for branch redundancy.",
        "alternatives": [],
    },
    "software_stack": ["FortiOS", "Cisco IOS"],
    "network_topology": "Star topology",
    "ip_addressing_strategy": "Private RFC1918",
    "vlan_design": "Segmented VLANs",
    "security_architecture": {"firewall": "NGFW"},
    "implementation_methodology": ["Phase 1: Assessment"],
    "project_timeline": [{"phase": "Assessment", "duration": "1 week", "activities": "Workshop"}],
    "testing_validation": "Acceptance testing",
    "documentation": "As-built docs",
    "training": "Admin training",
    "maintenance_support": "12-month SLA",
    "risks": ["Change window"],
    "cost_estimation": {"total_estimated_tnd": "To Be Confirmed"},
    "conclusion": "Proceed with discovery.",
}


class AiProposalNormalizerTests(unittest.TestCase):
    def test_normalizes_objectives_list_to_string(self) -> None:
        normalized = normalize_structured_proposal_payload(SAMPLE_AI_PAYLOAD)
        self.assertIsInstance(normalized["objectives"], str)
        self.assertIn("Deploy a secure firewall solution.", normalized["objectives"])

    def test_structured_proposal_accepts_normalized_payload(self) -> None:
        prepared = prepare_structured_proposal_payload(SAMPLE_AI_PAYLOAD)
        model = StructuredProposal.model_validate(prepared)
        self.assertEqual(model.title, "Network Upgrade")
        self.assertIn("Deploy a secure firewall", model.objectives)

    def test_validate_required_fields_raises_clear_error(self) -> None:
        with self.assertRaises(AIGenerationError) as context:
            validate_proposal_json_structure({"title": "Only title"})
        self.assertIn("missing required fields", str(context.exception).lower())

    def test_unnormalized_objectives_fail_schema_validation(self) -> None:
        with self.assertRaises(ValidationError):
            StructuredProposal.model_validate(SAMPLE_AI_PAYLOAD)


if __name__ == "__main__":
    unittest.main()
