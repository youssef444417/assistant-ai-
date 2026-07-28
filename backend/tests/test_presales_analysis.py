import unittest

from services.presales_analysis_service import (
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    DISCOVERY_PHASE_LABEL,
    MISSING_CONFIRMED,
    PRELIMINARY_ONLY_LABEL,
    apply_confidence_based_recommendations,
    assess_sizing_confidence,
    build_bom_from_technical_recommendations,
    can_recommend_exact_hardware,
    classify_project,
    enrich_proposal_presales_analysis,
    extract_requirements_from_text,
    ensure_proposal_consistency,
    HARDWARE_SIZING_MAP,
)


class PresalesAnalysisTests(unittest.TestCase):
    def test_extract_requirements_from_300_user_request(self) -> None:
        text = (
            "Acme Corp needs a network upgrade for 300 users across 4 branches. "
            "Requirements include Wi-Fi 6, VPN remote access, FortiGate NGFW HA pair, "
            "Active Directory integration, and SIEM monitoring with redundancy."
        )
        extracted = extract_requirements_from_text(text)
        self.assertEqual(extracted["employees"], 300)
        self.assertEqual(extracted["branches"], 4)
        self.assertTrue(extracted["wifi_required"])
        self.assertTrue(extracted["vpn_required"])
        self.assertTrue(extracted["firewall_required"])
        self.assertTrue(extracted["active_directory"])
        self.assertTrue(extracted["monitoring"])
        self.assertTrue(extracted["redundancy"])

    def test_classify_project_large(self) -> None:
        self.assertEqual(classify_project(300), "Large")
        self.assertEqual(classify_project(40), "Small")
        self.assertEqual(classify_project(100), "Medium")
        self.assertEqual(classify_project(600), "Enterprise")
        self.assertEqual(classify_project(600), "Enterprise")
        self.assertEqual(classify_project(0), MISSING_CONFIRMED)
        self.assertEqual(classify_project(MISSING_CONFIRMED), MISSING_CONFIRMED)

    def test_unknown_sizing_uses_to_be_confirmed_not_zero(self) -> None:
        extracted = extract_requirements_from_text("We need a secure network upgrade with VPN and Wi-Fi.")
        self.assertEqual(extracted["employees"], MISSING_CONFIRMED)
        self.assertEqual(extracted["branches"], MISSING_CONFIRMED)
        self.assertEqual(extracted["bandwidth"], MISSING_CONFIRMED)

    def test_sizing_confidence_low_without_critical_fields(self) -> None:
        analysis = extract_requirements_from_text("Secure network and firewall project.")
        meta = assess_sizing_confidence(analysis)
        self.assertEqual(meta["sizing_confidence"], CONFIDENCE_LOW)
        self.assertTrue(meta["preliminary_recommendations"])
        self.assertIn("employees", " ".join(meta["missing_sizing_fields"]).lower())

    def test_sizing_confidence_high_requires_full_sizing_and_scale(self) -> None:
        analysis = extract_requirements_from_text("200 users across 3 branch offices with 500 Mbps internet.")
        meta = assess_sizing_confidence(analysis)
        self.assertEqual(meta["sizing_confidence"], CONFIDENCE_HIGH)
        self.assertFalse(meta["preliminary_recommendations"])
        self.assertTrue(can_recommend_exact_hardware(analysis))

    def test_sizing_confidence_medium_when_employees_fifty_or_below(self) -> None:
        analysis = extract_requirements_from_text("40 users at 1 branch with 200 Mbps internet.")
        meta = assess_sizing_confidence(analysis)
        self.assertEqual(meta["sizing_confidence"], CONFIDENCE_MEDIUM)
        self.assertTrue(meta["preliminary_recommendations"])
        self.assertFalse(can_recommend_exact_hardware(analysis))

    def test_low_confidence_strips_exact_hardware(self) -> None:
        proposal = {
            "sizing_confidence": CONFIDENCE_LOW,
            "missing_sizing_fields": ["number of employees/users", "number of branches/sites"],
            "preliminary_recommendations": True,
            "recommendation_notice": "Preliminary only.",
            "presales_analysis": {"wifi_required": True},
            "technical_recommendations": {
                "equipment": [
                    {
                        "category": "Firewalls",
                        "recommended_product": "FortiGate 100F",
                        "qty": "2",
                        "justification": "HA pair.",
                    }
                ],
                "recommendation_rationale": "Test",
                "alternatives": [{"primary": "FortiGate", "alternative": "Palo Alto", "reason": "Alt"}],
            },
            "bill_of_materials": [{"item": "Firewalls", "model": "FortiGate 100F", "qty": "2", "unit": "unit", "notes": ""}],
        }
        result = apply_confidence_based_recommendations(proposal)
        product = result["technical_recommendations"]["equipment"][0]["recommended_product"]
        self.assertNotIn("FortiGate 100F", product)
        self.assertIn(DISCOVERY_PHASE_LABEL, product)
        self.assertEqual(result["technical_recommendations"]["alternatives"], [])

    def test_enrich_applies_sizing_and_bom(self) -> None:
        proposal = {
            "title": "Campus Upgrade",
            "presales_analysis": {
                "project_type": "Network Infrastructure Upgrade",
                "employees": 300,
                "branches": 4,
                "bandwidth": "500 Mbps",
                "wifi_required": True,
                "vpn_required": True,
                "firewall_required": True,
                "active_directory": True,
                "voip": False,
                "redundancy": True,
                "cloud": False,
                "monitoring": True,
                "estimated_growth": "15%",
                "_employees_confirmed": True,
                "_branches_confirmed": True,
                "_bandwidth_confirmed": True,
            },
            "project_classification": "Large",
            "technical_recommendations": {
                "equipment": [
                    {
                        "category": "Firewalls",
                        "recommended_product": "Generic NGFW",
                        "qty": "2",
                        "justification": "Perimeter HA pair.",
                    },
                    {
                        "category": "Switches",
                        "recommended_product": "Generic Switch",
                        "qty": "4",
                        "justification": "Access layer.",
                    },
                ],
                "recommendation_rationale": "Sized for headquarters.",
                "alternatives": [],
            },
            "bill_of_materials": [],
            "design_assumptions": [],
            "project_deliverables": [],
            "acceptance_criteria": [],
        }

        enriched = enrich_proposal_presales_analysis(
            proposal,
            document_text="300 users across 4 branches with 500 Mbps internet network upgrade",
        )

        self.assertEqual(enriched["project_classification"], "Large")
        self.assertEqual(enriched["sizing_confidence"], CONFIDENCE_HIGH)
        equipment = enriched["technical_recommendations"]["equipment"]
        self.assertIn("FortiGate 200F", equipment[0]["recommended_product"])
        self.assertIn("Catalyst 9400", equipment[1]["recommended_product"])
        self.assertGreaterEqual(len(enriched["bill_of_materials"]), 2)
        self.assertIn("VPN operational", enriched["acceptance_criteria"])
        self.assertIn("Network Design", enriched["project_deliverables"])

    def test_bom_built_from_technical_recommendations(self) -> None:
        proposal = {
            "technical_recommendations": {
                "equipment": [
                    {
                        "category": "Wireless",
                        "recommended_product": "Aruba AP-515",
                        "qty": "12",
                        "justification": "Wi-Fi 6 coverage.",
                    }
                ],
                "recommendation_rationale": "Test",
                "alternatives": [],
            }
        }
        bom = build_bom_from_technical_recommendations(proposal)
        self.assertEqual(bom[0]["model"], "Aruba AP-515")
        self.assertEqual(bom[0]["qty"], "12")

    def test_small_project_blocks_exact_hardware_tier(self) -> None:
        proposal = {
            "presales_analysis": {
                "employees": 35,
                "branches": 1,
                "bandwidth": "100 Mbps",
                "_employees_confirmed": True,
                "_branches_confirmed": True,
                "_bandwidth_confirmed": True,
            },
            "project_classification": "Small",
            "sizing_confidence": CONFIDENCE_HIGH,
            "technical_recommendations": {
                "equipment": [{"category": "Firewalls", "recommended_product": "", "qty": "1", "justification": ""}],
                "recommendation_rationale": "",
                "alternatives": [],
            },
        }
        result = ensure_proposal_consistency(proposal)
        self.assertEqual(result["sizing_confidence"], CONFIDENCE_MEDIUM)
        products = [
            row["recommended_product"]
            for row in result["technical_recommendations"]["equipment"]
        ]
        self.assertTrue(all("Preliminary" in p or DISCOVERY_PHASE_LABEL in p for p in products))
        self.assertNotIn(HARDWARE_SIZING_MAP["Small"]["Firewalls"], products)

    def test_vague_request_yields_preliminary_enrichment(self) -> None:
        proposal = {
            "title": "Network Project",
            "executive_summary": "Upgrade plan.",
            "technical_recommendations": {
                "equipment": [
                    {
                        "category": "Switches",
                        "recommended_product": "Cisco Catalyst 9300",
                        "qty": "4",
                        "justification": "Access layer.",
                    }
                ],
                "recommendation_rationale": "Initial draft.",
                "alternatives": [],
            },
            "bill_of_materials": [],
            "design_assumptions": [],
            "project_deliverables": [],
            "acceptance_criteria": [],
        }
        enriched = enrich_proposal_presales_analysis(
            proposal,
            document_text="Need network security and wireless for our offices.",
        )
        self.assertIn(enriched["sizing_confidence"], {CONFIDENCE_LOW, CONFIDENCE_MEDIUM})
        self.assertTrue(enriched["preliminary_recommendations"])
        self.assertNotIn("Cisco Catalyst 9300", str(enriched["technical_recommendations"]))


if __name__ == "__main__":
    unittest.main()
