import unittest

from services.template_engine import (
    MISSING_INFO_PLACEHOLDER,
    apply_template_defaults,
    build_template_system_prompt_addendum,
    clear_master_template_cache,
    get_structured_template,
    is_master_template_available,
    load_master_template,
    merge_ai_output_with_template,
    parse_master_template,
)
from services.template_engine import ensure_master_template


class TemplateEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_master_template_cache()

    def tearDown(self) -> None:
        clear_master_template_cache()

    def test_master_template_is_available(self) -> None:
        path = ensure_master_template()
        self.assertTrue(path.is_file())
        self.assertTrue(is_master_template_available())

    def test_load_master_template_extracts_structure(self) -> None:
        template = load_master_template()
        self.assertTrue(template.available)
        self.assertGreater(len(template.section_order), 5)
        self.assertIn("Scoop du projet", [section.title for section in template.section_order])
        self.assertGreater(len(template.company_information), 0)
        self.assertTrue(template.editable_field_keys)

    def test_structured_template_exposes_required_metadata(self) -> None:
        structured = get_structured_template()
        self.assertTrue(structured["available"])
        self.assertIn("section_order", structured)
        self.assertIn("placeholders", structured)
        self.assertIn("tables", structured)
        self.assertIn("legal_notices", structured)
        self.assertIn("company_information", structured)
        self.assertEqual(structured["missing_info_placeholder"], MISSING_INFO_PLACEHOLDER)

    def test_generation_rules_prompt_enforces_template_priority(self) -> None:
        prompt = build_template_system_prompt_addendum()
        self.assertIn("MASTER TEMPLATE AUTHORITY", prompt)
        self.assertIn("Template layout has priority over AI creativity", prompt)
        self.assertIn(MISSING_INFO_PLACEHOLDER, prompt)
        self.assertIn("DO NOT rewrite company information", prompt)

    def test_proposal_generator_system_rules_match_absolute_policy(self) -> None:
        from services.template_engine import build_proposal_generator_system_rules

        rules = build_proposal_generator_system_rules()
        self.assertIn("Prologic AI Proposal Generator", rules)
        self.assertIn("Return ONLY a valid JSON object", rules)
        self.assertIn("executive_summary", rules)
        self.assertIn("If template engine rules are provided below, they override generic instructions", rules)
        self.assertIn("To Be Confirmed", rules)
        self.assertIn("employees > 50", rules)
        self.assertIn("Preliminary Recommendation Only", rules)

    def test_apply_template_defaults_fills_missing_fields(self) -> None:
        merged = apply_template_defaults({"title": "Network Upgrade", "client": "Acme"})
        self.assertEqual(merged["executive_summary"], MISSING_INFO_PLACEHOLDER)
        self.assertEqual(merged["recommended_hardware"][0]["product"], MISSING_INFO_PLACEHOLDER)
        self.assertEqual(merged["cost_estimation"]["total_estimated_tnd"], MISSING_INFO_PLACEHOLDER)

    def test_merge_ai_output_preserves_existing_content(self) -> None:
        proposal = {
            "title": "Network Upgrade",
            "client": "Acme",
            "executive_summary": "Existing summary.",
            "client_requirements": "",
        }
        merged = merge_ai_output_with_template(proposal)
        self.assertEqual(merged["executive_summary"], "Existing summary.")
        self.assertEqual(merged["client_requirements"], MISSING_INFO_PLACEHOLDER)

    def test_parse_master_template_detects_tables_and_header(self) -> None:
        path = ensure_master_template()
        template = parse_master_template(path)
        self.assertTrue(template.header_text)
        self.assertGreaterEqual(len(template.tables), 1)
        self.assertTrue(any(table.editable for table in template.tables))


if __name__ == "__main__":
    unittest.main()
