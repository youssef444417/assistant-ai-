import unittest

from services.pdf_export_service import generate_pdf, normalize_proposal
from services.technical_recommendation_service import (
    enrich_proposal_recommendations,
    normalize_technical_recommendations,
)


SAMPLE_TECHNICAL_RECOMMENDATIONS = {
    "equipment": [
        {
            "category": "Switches",
            "recommended_product": "Cisco Catalyst 9300-48P",
            "qty": "4",
            "justification": "Supports PoE, VLANs, enterprise access layer and future expansion.",
        },
        {
            "category": "Firewalls",
            "recommended_product": "Fortinet FortiGate 100F (HA)",
            "qty": "2",
            "justification": "High availability pair providing NGFW, IPS, SSL inspection and VPN.",
        },
        {
            "category": "Wireless",
            "recommended_product": "Aruba AP-515",
            "qty": "12",
            "justification": "Enterprise Wi-Fi 6 coverage for approximately 100 users.",
        },
        {
            "category": "UPS",
            "recommended_product": "APC Smart-UPS 3000VA",
            "qty": "2",
            "justification": "Protects critical networking infrastructure during outages.",
        },
    ],
    "recommendation_rationale": (
        "The proposed stack is sized for a 100-user headquarters with dual-core switching "
        "for redundancy, HA firewalls for perimeter security, and Wi-Fi 6 density aligned to "
        "open-office coverage. Quantities allow 25% growth without immediate hardware refresh."
    ),
    "alternatives": [
        {
            "primary": "Cisco Catalyst 9300",
            "alternative": "Juniper EX4400",
            "reason": "Suitable alternative depending on customer standards.",
        },
        {
            "primary": "FortiGate 100F",
            "alternative": "Palo Alto PA-440",
            "reason": "Alternative NGFW platform.",
        },
    ],
}


class TechnicalRecommendationTests(unittest.TestCase):
    def test_normalize_technical_recommendations_coerces_aliases(self) -> None:
        raw = {
            "equipment": [
                {
                    "category": "Switches",
                    "product": "Cisco 9300",
                    "quantity": 2,
                    "rationale": "PoE access layer.",
                }
            ],
            "rationale": "Sized for 50 users.",
            "alternatives": [],
        }
        normalized = normalize_technical_recommendations(raw)
        self.assertEqual(normalized["equipment"][0]["recommended_product"], "Cisco 9300")
        self.assertEqual(normalized["equipment"][0]["qty"], "2")
        self.assertEqual(normalized["recommendation_rationale"], "Sized for 50 users.")

    def test_enrich_syncs_recommended_hardware(self) -> None:
        proposal = {
            "title": "Test",
            "technical_recommendations": SAMPLE_TECHNICAL_RECOMMENDATIONS,
            "recommended_hardware": [],
        }
        enriched = enrich_proposal_recommendations(proposal)
        self.assertEqual(len(enriched["recommended_hardware"]), 4)
        self.assertEqual(enriched["recommended_hardware"][0]["product"], "Cisco Catalyst 9300-48P")

    def test_pdf_export_includes_technical_recommendations(self) -> None:
        from tests.test_proposal_export import ProposalExportTests

        base = ProposalExportTests()
        base.setUp()
        proposal = dict(base.mock_proposal)
        proposal["technical_recommendations"] = SAMPLE_TECHNICAL_RECOMMENDATIONS

        result = generate_pdf(
            {"proposal": proposal},
            filename="test_technical_recommendations.pdf",
        )
        self.assertTrue(result["file_path"].endswith(".pdf"))

        normalized = normalize_proposal({"proposal": proposal})
        self.assertIn("technical_recommendations", normalized)


if __name__ == "__main__":
    unittest.main()
