import unittest

from core.exceptions import AIGenerationError
from core.json_utils import extract_json_content, parse_ai_json_response


class JsonUtilsTests(unittest.TestCase):
    def test_parses_plain_json_object(self) -> None:
        parsed = parse_ai_json_response('{"title": "Proposal", "sections": {}}')
        self.assertEqual(parsed["title"], "Proposal")

    def test_parses_json_inside_markdown_fence(self) -> None:
        raw = """Here is the proposal:
```json
{
  "title": "Proposal"
}
```
Let me know if you need changes."""
        parsed = parse_ai_json_response(raw)
        self.assertEqual(parsed["title"], "Proposal")

    def test_parses_json_with_unclosed_opening_fence(self) -> None:
        raw = """```json
{
"title":"Proposal"
}
"""
        parsed = parse_ai_json_response(raw)
        self.assertEqual(parsed["title"], "Proposal")

    def test_extracts_first_valid_object_when_extra_text_present(self) -> None:
        raw = """Sure, here you go:
{
  "title": "First",
  "value": 1
}
And another object {"title": "Second"}"""
        parsed = parse_ai_json_response(raw)
        self.assertEqual(parsed["title"], "First")

    def test_extract_json_content_returns_serializable_string(self) -> None:
        raw = "```json\n{\"title\": \"Proposal\"}\n```"
        extracted = extract_json_content(raw)
        self.assertIn("Proposal", extracted)

    def test_raises_and_logs_on_invalid_json(self) -> None:
        with self.assertRaises(AIGenerationError) as context:
            parse_ai_json_response("This is not JSON at all.")
        self.assertIn("JSON parse error", str(context.exception))

    def test_raises_on_empty_response(self) -> None:
        with self.assertRaises(AIGenerationError):
            parse_ai_json_response("   ")


if __name__ == "__main__":
    unittest.main()
