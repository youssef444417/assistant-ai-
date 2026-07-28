import unittest

from services.infrastructure_sizing_service import (
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    compute_infrastructure_sizing,
    enrich_infrastructure_sizing,
)
from services.presales_analysis_service import (
    DISCOVERY_PHASE_LABEL,
    enrich_proposal_presales_analysis,
)


class InfrastructureSizingTests(unittest.TestCase):
    def test_high_confidence_300_user_sizing(self) -> None:
        analysis = {
            "employees": 300,
            "branches": 4,
            "bandwidth": "500 Mbps",
            "wifi_required": True,
            "vpn_required": True,
            "firewall_required": True,
            "active_directory": True,
            "voip": True,
            "redundancy": True,
            "cloud": False,
            "monitoring": True,
            "estimated_growth": "15%",
            "_employees_confirmed": True,
            "_branches_confirmed": True,
            "_bandwidth_confirmed": True,
        }
        result = compute_infrastructure_sizing(
            analysis,
            sizing_confidence=CONFIDENCE_HIGH,
            project_classification="Large",
        )
        report = result["infrastructure_sizing_report"]
        self.assertEqual(report["employees"], "300")
        self.assertEqual(report["branches"], "4")
        self.assertEqual(report["sizing_confidence"], CONFIDENCE_HIGH)
        self.assertIn("FortiGate", result["equipment"][0]["recommended_product"])

        equipment = result["equipment"]
        categories = {row["category"] for row in equipment}
        self.assertIn("Firewalls", categories)
        self.assertIn("Access Switches", categories)
        self.assertIn("Wireless Access Points", categories)
        self.assertIn("UPS", categories)
        self.assertTrue(all(row.get("confidence") for row in equipment))
        self.assertTrue(all(row.get("justification") for row in equipment))

    def test_unknown_employees_low_confidence(self) -> None:
        analysis = {
            "employees": "To Be Confirmed",
            "branches": "To Be Confirmed",
            "bandwidth": "To Be Confirmed",
            "wifi_required": True,
            "vpn_required": True,
            "firewall_required": True,
            "redundancy": False,
        }
        result = compute_infrastructure_sizing(
            analysis,
            sizing_confidence=CONFIDENCE_LOW,
            project_classification="To Be Confirmed",
        )
        report = result["infrastructure_sizing_report"]
        self.assertEqual(report["sizing_confidence"], CONFIDENCE_LOW)
        for row in result["equipment"]:
            self.assertIn(row["confidence"], {CONFIDENCE_LOW, CONFIDENCE_MEDIUM})
            if row["confidence"] == CONFIDENCE_LOW:
                self.assertTrue(
                    "Discovery required" in row["qty"] or "(est.)" in row["qty"],
                    msg=f"Unexpected qty for low confidence: {row['qty']}",
                )
        self.assertGreater(len(result["engineering_notes"]), 2)

    def test_enrich_proposal_adds_sizing_sections(self) -> None:
        proposal = {
            "presales_analysis": {
                "employees": 120,
                "branches": 2,
                "bandwidth": "200 Mbps",
                "wifi_required": True,
                "vpn_required": True,
                "firewall_required": True,
                "active_directory": True,
                "voip": False,
                "redundancy": True,
                "cloud": True,
                "monitoring": False,
                "estimated_growth": "10%",
                "_employees_confirmed": True,
                "_branches_confirmed": True,
                "_bandwidth_confirmed": True,
            },
            "project_classification": "Medium",
            "sizing_confidence": CONFIDENCE_HIGH,
            "technical_recommendations": {"equipment": [], "recommendation_rationale": "", "alternatives": []},
            "bill_of_materials": [],
            "design_assumptions": [],
            "project_deliverables": [],
            "acceptance_criteria": [],
        }
        enriched = enrich_proposal_presales_analysis(
            proposal,
            document_text="120 users across 2 branches with 200 Mbps",
        )
        self.assertIn("infrastructure_sizing_report", enriched)
        self.assertIn("engineering_notes", enriched)
        self.assertGreater(len(enriched["bill_of_materials"]), 5)
        self.assertGreater(len(enriched["technical_recommendations"]["equipment"]), 5)
        first = enriched["technical_recommendations"]["equipment"][0]
        self.assertIn("confidence", first)
        self.assertIn("justification", first)

    def test_no_exact_sku_when_medium_confidence(self) -> None:
        analysis = {
            "employees": 40,
            "branches": 1,
            "bandwidth": "100 Mbps",
            "wifi_required": True,
            "firewall_required": True,
            "_employees_confirmed": True,
            "_branches_confirmed": True,
            "_bandwidth_confirmed": True,
        }
        result = compute_infrastructure_sizing(
            analysis,
            sizing_confidence=CONFIDENCE_MEDIUM,
            project_classification="Small",
        )
        for row in result["equipment"]:
            self.assertIn("Preliminary", row["recommended_product"])
            self.assertIn(row["confidence"], {CONFIDENCE_MEDIUM, CONFIDENCE_LOW})


if __name__ == "__main__":
    unittest.main()
