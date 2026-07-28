import unittest
from unittest.mock import patch

from services.knowledge_grounding_service import (
    build_grounded_knowledge_context,
    clear_knowledge_grounding_cache,
    ground_proposal_generation,
    retrieve_relevant_knowledge,
)
from services.ai_service import build_rag_system_prompt


class KnowledgeGroundingTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_knowledge_grounding_cache()

    def tearDown(self) -> None:
        clear_knowledge_grounding_cache()

    def test_retrieve_relevant_knowledge_returns_chunks(self) -> None:
        query = (
            "Enterprise network upgrade with firewall VPN Wi-Fi deployment "
            "following implementation phases and kickoff meetings."
        )
        result = retrieve_relevant_knowledge(query)

        self.assertGreater(len(result.retrieved_chunks), 0)
        self.assertGreater(len(result.document_names), 0)
        self.assertTrue(result.knowledge_influenced)
        self.assertTrue(all(chunk.similarity_score >= 0 for chunk in result.retrieved_chunks))

    def test_methodology_chunks_rank_for_implementation_query(self) -> None:
        result = retrieve_relevant_knowledge(
            "Need PMP methodology with kickoff progress meetings and agile scrum delivery phases."
        )
        doc_names = {chunk.document_name for chunk in result.retrieved_chunks}
        self.assertTrue(
            "methodology.md" in doc_names or "project_phases.md" in doc_names,
            f"Expected methodology docs, got {doc_names}",
        )

    def test_grounded_context_includes_rules_not_debug_markers(self) -> None:
        retrieval = retrieve_relevant_knowledge("Secure network architecture with Prologic approach.")
        context = build_grounded_knowledge_context(retrieval)

        self.assertIn("PROLOGIC KNOWLEDGE GROUNDING", context)
        self.assertIn("NEVER copy knowledge chunks verbatim", context)
        self.assertIn("RETRIEVED PROLOGIC KNOWLEDGE", context)
        self.assertNotIn("[RAG DEBUG]", context)

    def test_build_rag_system_prompt_uses_retrieved_knowledge(self) -> None:
        prompt = build_rag_system_prompt(
            "Campus network redesign with phased implementation and PMA project tracking."
        )
        self.assertIn("RETRIEVED PROLOGIC KNOWLEDGE", prompt)
        self.assertIn("[USER REQUEST — client requirements]", prompt)
        self.assertNotIn("[RAG DEBUG]", prompt)

    @patch("services.knowledge_grounding_service.get_settings")
    def test_debug_logging_when_debug_enabled(self, mock_settings) -> None:
        mock_settings.return_value.DEBUG = True

        with self.assertLogs("services.knowledge_grounding_service", level="INFO") as logs:
            ground_proposal_generation("Firewall deployment with Fortinet and Cisco switching.")

        joined = "\n".join(logs.output)
        self.assertIn("[RAG DEBUG]", joined)
        self.assertIn("knowledge_influenced=", joined)
        self.assertIn("score=", joined)

    @patch("services.knowledge_grounding_service.get_settings")
    def test_no_debug_logging_when_debug_disabled(self, mock_settings) -> None:
        mock_settings.return_value.DEBUG = False

        with self.assertLogs("services.knowledge_grounding_service", level="INFO") as logs:
            ground_proposal_generation("Datacenter virtualization project.")

        joined = "\n".join(logs.output)
        self.assertNotIn("[RAG DEBUG]", joined)


if __name__ == "__main__":
    unittest.main()
