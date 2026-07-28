"""
AI service — business layer for technical offer generation.

Orchestrates RAG prompt assembly (Prologic knowledge base) and delegates
API calls to ai/client.py. No HTTP or database logic belongs in this module.
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path

import httpx

from ai.client import OpenRouterClient as StructuredOpenRouterClient
from ai.client import get_openrouter_client as get_structured_openrouter_client
from ai.prompts.schemas import TechnicalOfferResponse
from app.config import Settings, get_settings
from core.exceptions import AIGenerationError
from core.json_utils import parse_ai_json_response
from fastapi import HTTPException
from schemas.proposal import StructuredProposal
from services.knowledge_grounding_service import ground_proposal_generation
from services.presales_analysis_service import (
    PRESALES_ANALYSIS_ENGINE_INSTRUCTIONS,
    build_presales_analysis_context,
    enrich_proposal_presales_analysis,
    extract_requirements_from_text,
)
from services.technical_recommendation_service import (
    TECHNICAL_RECOMMENDATION_ENGINE_INSTRUCTIONS,
    enrich_proposal_recommendations,
)
from services.template_engine import (
    MISSING_INFO_PLACEHOLDER,
    build_proposal_generator_system_rules,
    build_template_system_prompt_addendum,
    build_template_user_prompt_addendum,
    is_master_template_available,
    merge_ai_output_with_template,
)

logger = logging.getLogger(__name__)

KNOWLEDGE_EXTRACTED_DIR = Path(__file__).resolve().parent.parent / "knowledge_base" / "extracted"

# Stable read order and section labels for RAG context assembly.
KNOWLEDGE_FILE_LABELS: tuple[tuple[str, str], ...] = (
    ("company_profile.md", "COMPANY PROFILE"),
    ("offer_structure.md", "OFFER STRUCTURE"),
    ("writing_style.md", "WRITING STYLE"),
    ("methodology.md", "METHODOLOGY"),
    ("project_phases.md", "PROJECT PHASES"),
    ("pma_system.md", "PMA SYSTEM"),
)

PROLOGIC_SYSTEM_PROMPT_BASE = build_proposal_generator_system_rules()

ENTERPRISE_PROPOSAL_JSON_SCHEMA = """
Return ONLY valid JSON (no markdown fences, no commentary) matching this exact structure:

{
  "title": "string — proposal title",
  "client": "string — client name (infer from request or use 'Client')",
  "date": "string — proposal date",
  "version": "string — e.g. 1.0",
  "presales_analysis": {
    "project_type": "string",
    "employees": "integer or To Be Confirmed — NEVER 0 for unknown",
    "branches": "integer or To Be Confirmed — NEVER 0 for unknown",
    "bandwidth": "string e.g. 500 Mbps or To Be Confirmed",
    "wifi_required": false,
    "vpn_required": false,
    "firewall_required": false,
    "active_directory": false,
    "voip": false,
    "redundancy": false,
    "cloud": false,
    "monitoring": false,
    "estimated_growth": "string or To Be Confirmed"
  },
  "project_classification": "Small | Medium | Large | Enterprise | To Be Confirmed",
  "sizing_confidence": "HIGH | MEDIUM | LOW",
  "missing_sizing_fields": ["list of missing critical sizing fields"],
  "preliminary_recommendations": true,
  "recommendation_notice": "string — state when client discovery is required",
  "design_assumptions": ["string — bullet assumptions, no invented client facts"] or "string",
  "bill_of_materials": [
    {
      "item": "string — category",
      "model": "string — product model",
      "qty": "string or number",
      "unit": "string — e.g. unit, license",
      "notes": "string — sizing notes"
    }
  ],
  "project_deliverables": ["Network Design", "High-Level Diagram", "..."],
  "acceptance_criteria": ["VPN operational", "Firewall validated", "..."],
  "executive_summary": "string",
  "client_requirements": "string — structured summary of client needs",
  "problem_analysis": "string — current situation / problem analysis",
  "objectives": "string — measurable project objectives",
  "proposed_solution": "string — proposed technical solution",
  "network_architecture": "string — network architecture overview",
  "recommended_hardware": [
    {
      "category": "Firewalls | Switches | Routers | Wireless APs | Servers | UPS | Cabling",
      "product": "string — recommended product/model",
      "rationale": "string — why this was selected"
    }
  ],
  "technical_recommendations": {
    "equipment": [
      {
        "category": "Switches | Firewalls | Wireless | Routers | Servers | UPS | Cabling",
        "recommended_product": "string — vendor model (include HA notation if applicable)",
        "qty": "string or number — realistic quantity sized to project",
        "justification": "string — capacity, PoE, throughput, coverage, redundancy, etc."
      }
    ],
    "recommendation_rationale": "string — Recommendation Rationale: explain capacity, scalability, redundancy, security, and maintenance (not a hardware list)",
    "alternatives": [
      {
        "primary": "string — primary recommended product",
        "alternative": "string — comparable enterprise alternative",
        "reason": "string — when/why the alternative fits (e.g. customer standards)"
      }
    ]
  },
  "software_stack": ["string"] or "string",
  "network_topology": "string — topology description",
  "ip_addressing_strategy": "string",
  "vlan_design": "string",
  "security_architecture": {
    "firewall": "string",
    "vpn": "string",
    "mfa": "string",
    "ids_ips": "string",
    "backup": "string",
    "monitoring": "string"
  },
  "implementation_methodology": ["Phase 1: ...", "Phase 2: ..."],
  "project_timeline": [
    {"phase": "string", "duration": "string — estimated duration", "activities": "string"}
  ],
  "testing_validation": "string",
  "documentation": "string",
  "training": "string",
  "maintenance_support": "string",
  "risks": ["string — risk with mitigation"],
  "cost_estimation": {
    "hardware": "string — amount or range in TND",
    "software_licensing": "string",
    "professional_services": "string",
    "training": "string",
    "maintenance_support": "string",
    "total_estimated_tnd": "string"
  },
  "conclusion": "string"
}

OUTPUT RULES:
1. Return ONLY valid JSON — no markdown, explanations, or code fences before/after.
2. Double quotes only; no trailing commas, comments, or undefined values.
3. Include every required field exactly once.
4. Use "To Be Confirmed" for missing data — never use 0 as a default.
5. sizing_confidence LOW when employees, branches, or bandwidth are missing.
6. Exact hardware only when employees > 50 AND branches AND bandwidth are defined.
7. Otherwise use "To Be Confirmed (requires discovery phase)" and "Preliminary Recommendation Only".
8. Professional Prologic presales tone; ground in client request and retrieved knowledge.
9. Ensure JSON is fully parsable before returning — regenerate silently if invalid.
"""

STRUCTURED_PROPOSAL_USER_SUFFIX = ENTERPRISE_PROPOSAL_JSON_SCHEMA

PROJECT_SCOPE_SYSTEM_PROMPT = f"""Vous êtes un ingénieur avant-vente senior chez Prologic Tunisia.
Votre mission est de rédiger la section « Scoop du projet » d'une offre technique professionnelle.

STYLE ET TON (obligatoire) :
- Rédigez en français, sur un registre formel et professionnel, aligné sur les sections
  « Mode de fonctionnement du projet » et « Organisation des réunions » du modèle Prologic.
- Utilisez des phrases complètes, structurées et orientées client.
- Vous pouvez employer des listes à puces avec le tiret « - » pour les périmètres et hypothèses.
- N'utilisez PAS de titres markdown (#, ##), de blocs de code, ni de commentaires méta.

RÈGLES DE CONTENU :
1. Couvrez explicitement : contexte/background du projet, éléments INCLUS (périmètre),
   éléments EXCLUS (hors périmètre), et hypothèses clés.
2. Ne inventez jamais de faits client absents du cahier des charges ou des entrées ingénieur.
3. Si une information requise est manquante, utilisez exactement cette formulation :
   "{MISSING_INFO_PLACEHOLDER}"
4. Retournez uniquement le texte final prêt à être inséré dans un document Word (paragraphes
   et puces simples, sans en-têtes markdown)."""

PROJECT_SCOPE_TONE_REFERENCE = """
Référence de ton Prologic (extrait — ne pas recopier mot pour mot) :
- « Nous suivons l'ensemble des processus de gestion de projet, y compris l'initiation,
  la planification, l'exécution, le contrôle et la clôture. »
- « Kickoff Meeting : une réunion planifiée pour débuter officiellement le service, aligner
  les attentes, valider les objectifs, les rôles et les responsabilités. »
"""


def build_engineer_input_from_proposal(proposal: dict) -> dict:
    """Extract presales/engineer fields used to ground the Scoop du projet section."""
    return {
        "proposed_solution": proposal.get("proposed_solution") or "",
        "client_requirements": proposal.get("client_requirements") or "",
        "objectives": proposal.get("objectives") or "",
        "project_deliverables": proposal.get("project_deliverables") or [],
        "acceptance_criteria": proposal.get("acceptance_criteria") or [],
        "design_assumptions": proposal.get("design_assumptions") or [],
        "recommendation_notice": proposal.get("recommendation_notice") or "",
    }


def build_sizing_context_from_proposal(proposal: dict) -> dict | None:
    """Build optional sizing/recommendation context for project scope generation."""
    report = proposal.get("infrastructure_sizing_report")
    has_report = isinstance(report, dict) and bool(report)
    has_recommendations = bool(proposal.get("technical_recommendations")) or bool(
        proposal.get("recommended_hardware")
    )
    if not has_report and not has_recommendations:
        return None

    context: dict = {}
    if proposal.get("sizing_confidence"):
        context["sizing_confidence"] = proposal.get("sizing_confidence")
    if proposal.get("project_classification"):
        context["project_classification"] = proposal.get("project_classification")
    if has_report:
        context["infrastructure_sizing_report"] = report
    if proposal.get("technical_recommendations"):
        context["technical_recommendations"] = proposal.get("technical_recommendations")
    if proposal.get("recommended_hardware"):
        context["recommended_hardware"] = proposal.get("recommended_hardware")
    return context or None


def build_project_scope_user_prompt(
    cahier_des_charges_text: str,
    engineer_input: dict,
    sizing_context: dict | None = None,
) -> str:
    """Assemble the user prompt for Scoop du projet generation."""
    engineer_json = json.dumps(engineer_input, ensure_ascii=False, indent=2)
    sizing_section = (
        json.dumps(sizing_context, ensure_ascii=False, indent=2)
        if sizing_context
        else "Non fourni."
    )

    return f"""Rédigez la section « Scoop du projet » pour l'offre technique Prologic ci-dessous.

{PROJECT_SCOPE_TONE_REFERENCE.strip()}

CAHIER DES CHARGES (texte extrait) :
{cahier_des_charges_text.strip()}

ENTRÉES INGÉNIEUR / PRÉVENTE (JSON structuré) :
{engineer_json}

CONTEXTE DIMENSIONNEMENT / RECOMMANDATIONS (JSON, optionnel) :
{sizing_section}

STRUCTURE ATTENDUE DU TEXTE (sans titres markdown) :
1. Un paragraphe d'introduction sur le contexte et les enjeux du projet.
2. Une section « Périmètre inclus » avec des puces « - » listant les éléments couverts.
3. Une section « Hors périmètre » avec des puces « - » listant les exclusions explicites.
4. Une section « Hypothèses clés » avec des puces « - » pour les hypothèses de travail.

Rappel : utilisez exactement « {MISSING_INFO_PLACEHOLDER} » pour toute information manquante.
Retournez uniquement le texte final en français."""


def _clean_project_scope_text(raw_text: str) -> str:
    """Strip markdown fences and leading headings from LLM output."""
    text = (raw_text or "").strip()
    if not text:
        return ""

    fence_match = re.search(r"```(?:markdown|text)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            stripped = stripped.lstrip("#").strip()
        lines.append(stripped if stripped else "")
    return "\n".join(lines).strip()


async def generate_project_scope_section(
    cahier_des_charges_text: str,
    engineer_input: dict,
    sizing_context: dict | None = None,
    *,
    client: StructuredOpenRouterClient | None = None,
) -> str:
    """
    Generate the « Scoop du projet » section as French plain text via the LLM client.

    Uses the cahier des charges, structured engineer/presales input, and optional
    sizing context. Missing facts must use MISSING_INFO_PLACEHOLDER.
    """
    normalized_cdc = (cahier_des_charges_text or "").strip()
    if not normalized_cdc:
        raise AIGenerationError("cahier_des_charges_text is required to generate project scope.")

    if not isinstance(engineer_input, dict):
        raise AIGenerationError("engineer_input must be a dictionary.")

    user_prompt = build_project_scope_user_prompt(
        normalized_cdc,
        engineer_input,
        sizing_context,
    )
    openrouter_client = client or get_structured_openrouter_client()

    logger.info(
        "Generating project scope section (cdc_chars=%d, engineer_keys=%d, has_sizing=%s)",
        len(normalized_cdc),
        len(engineer_input),
        sizing_context is not None,
    )

    try:
        raw_text = await openrouter_client.generate_text_response(
            user_prompt=user_prompt,
            system_prompt=PROJECT_SCOPE_SYSTEM_PROMPT,
        )
    except HTTPException as exc:
        logger.error("OpenRouter HTTP error during project scope generation: %s", exc.detail)
        raise AIGenerationError(str(exc.detail)) from exc
    except AIGenerationError:
        raise
    except Exception as exc:
        logger.exception("Project scope generation failed")
        raise AIGenerationError(f"Project scope generation failed: {exc}") from exc

    cleaned = _clean_project_scope_text(raw_text)
    if not cleaned:
        raise AIGenerationError("Project scope generation returned empty content.")

    logger.info("Project scope section generated (%d chars)", len(cleaned))
    return cleaned


async def enrich_proposal_with_project_scope(
    proposal_data: dict,
    cahier_des_charges_text: str,
    *,
    client: StructuredOpenRouterClient | None = None,
) -> dict:
    """Attach generated « Scoop du projet » text to the structured proposal payload."""
    engineer_input = build_engineer_input_from_proposal(proposal_data)
    sizing_context = build_sizing_context_from_proposal(proposal_data)
    scope_text = await generate_project_scope_section(
        cahier_des_charges_text,
        engineer_input,
        sizing_context,
        client=client,
    )
    enriched = dict(proposal_data)
    enriched["project_scope"] = scope_text
    return enriched


class OpenRouterClient:
    """Minimal compatibility wrapper for callers expecting an OpenRouter client."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    async def generate(self, prompt: str) -> str:
        """Delegate to the reusable OpenRouter response helper."""
        return await generate_ai_response(prompt)


def get_openrouter_client() -> OpenRouterClient:
    """Backward-compatible factory for existing imports."""
    return OpenRouterClient()


def _read_knowledge_file(file_path: Path) -> str | None:
    """Read a single markdown knowledge file, returning None if missing or empty."""
    if not file_path.is_file():
        logger.warning("Knowledge file not found: %s", file_path)
        return None

    try:
        content = file_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        logger.error("Failed to read knowledge file %s: %s", file_path, exc)
        return None

    if not content:
        logger.warning("Knowledge file is empty: %s", file_path)
        return None

    return content


@lru_cache(maxsize=1)
def load_prologic_knowledge() -> str:
    """
    Load and merge all markdown files from the extracted Prologic knowledge base.

    Each file is wrapped in a labeled section for RAG grounding, e.g.:

    [COMPANY PROFILE]
    ...

    Content is cached after the first load for the lifetime of the process.
    """
    sections: list[str] = []

    for filename, label in KNOWLEDGE_FILE_LABELS:
        file_path = KNOWLEDGE_EXTRACTED_DIR / filename
        content = _read_knowledge_file(file_path)
        if content is None:
            continue

        sections.append(f"[{label}]\n{content}")
        logger.debug("Loaded knowledge section: %s", label)

    if not sections:
        logger.warning(
            "No Prologic knowledge files loaded from %s. "
            "Run build_knowledge_base() to generate extracted markdown files.",
            KNOWLEDGE_EXTRACTED_DIR,
        )
        return ""

    combined = "\n\n".join(sections)
    logger.info(
        "Prologic knowledge loaded (%d sections, %d characters)",
        len(sections),
        len(combined),
    )
    return combined


def clear_prologic_knowledge_cache() -> None:
    """Clear the cached knowledge base (useful for tests or after regeneration)."""
    load_prologic_knowledge.cache_clear()
    logger.info("Prologic knowledge cache cleared")


def build_rag_system_prompt(user_input: str) -> str:
    """
    Build the full RAG system prompt with Prologic rules, retrieved knowledge, and user input.

    Runs targeted knowledge retrieval before every AI call so proposals are grounded in
    the most relevant Prologic methodology, structure, and writing style.
    """
    normalized_input = (user_input or "").strip()

    if not normalized_input:
        raise AIGenerationError("User input is required to generate a proposal.")

    grounded_knowledge, retrieval = ground_proposal_generation(normalized_input)

    parts = [
        PROLOGIC_SYSTEM_PROMPT_BASE,
        "",
        grounded_knowledge,
        "",
        "[USER REQUEST — client requirements]",
        normalized_input,
    ]

    if is_master_template_available():
        template_rules = build_template_system_prompt_addendum()
        if template_rules:
            parts.extend(["", template_rules])

    logger.info(
        "RAG grounding applied (chunks=%d, influenced=%s, docs=%s)",
        len(retrieval.retrieved_chunks),
        retrieval.knowledge_influenced,
        retrieval.document_names,
    )

    return "\n".join(parts)


def build_structured_proposal_user_prompt() -> str:
    """
    Build the user message for structured JSON proposal generation.

    Project-specific content lives in the RAG system prompt; this message
    enforces the required JSON output schema and master template field order.
    """
    prompt = STRUCTURED_PROPOSAL_USER_SUFFIX.strip()
    prompt = f"{prompt}\n\n{PRESALES_ANALYSIS_ENGINE_INSTRUCTIONS.strip()}"
    prompt = f"{prompt}\n\n{TECHNICAL_RECOMMENDATION_ENGINE_INSTRUCTIONS.strip()}"
    if is_master_template_available():
        template_addendum = build_template_user_prompt_addendum()
        if template_addendum:
            prompt = f"{prompt}\n\n{template_addendum}"
    return prompt


def _read_response_text(response: httpx.Response) -> str:
    """Return response body text, supporting test doubles that expose text as a callable."""
    text_value = response.text
    if callable(text_value):
        text_value = text_value()
    return str(text_value or "")


def _extract_openrouter_error_detail(response: httpx.Response) -> str:
    """Extract a human-readable error message from a non-200 OpenRouter response."""
    try:
        payload = response.json()
        if callable(payload):
            payload = payload()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict) and error.get("message"):
                return str(error["message"])
    except (ValueError, TypeError, AttributeError):
        pass

    text = _read_response_text(response).strip()
    return text or f"OpenRouter returned status {response.status_code}"


async def generate_ai_response(
    prompt: str,
    *,
    system_prompt: str | None = None,
) -> str:
    """Send a prompt to OpenRouter and return only the generated text."""
    if not prompt or not prompt.strip():
        raise AIGenerationError("Prompt text is required to generate content.")

    settings = get_settings()
    if not settings.OPENROUTER_API_KEY.strip():
        raise AIGenerationError("Missing OPENROUTER_API_KEY in .env")

    payload = {
        "model": settings.effective_openrouter_model,
        "max_tokens": 8000,
        "messages": [
            {
                "role": "system",
                "content": system_prompt or PROLOGIC_SYSTEM_PROMPT_BASE,
            },
            {"role": "user", "content": prompt},
        ],
    }

    logger.debug("OpenRouter request with RAG system prompt (%d chars)", len(payload["messages"][0]["content"]))

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )

        if response.status_code != 200:
            detail = _extract_openrouter_error_detail(response)
            raise AIGenerationError(detail)

        data = response.json()
        return data["choices"][0]["message"]["content"]
    except AIGenerationError:
        raise
    except Exception as exc:
        logger.exception("OpenRouter request failed")
        raise AIGenerationError(str(exc)) from exc


def validate_generation_inputs(
    client_requirement: str,
    engineer_solution: str,
) -> tuple[str, str]:
    """
    Validate and normalize the required text inputs before calling OpenRouter.

    Raises AIGenerationError when either input is missing or blank.
    """
    requirement = (client_requirement or "").strip()
    solution = (engineer_solution or "").strip()

    if not requirement:
        raise AIGenerationError(
            "Client requirement text is required to generate a technical offer."
        )

    if not solution:
        raise AIGenerationError(
            "Engineer solution text is required to generate a technical offer."
        )

    return requirement, solution


def build_user_request_text(
    client_requirement: str,
    engineer_solution: str,
    template_context: str | None = None,
) -> str:
    """Combine project inputs into a single user request block for RAG prompting."""
    template_section = (
        template_context.strip()
        if template_context and template_context.strip()
        else "Not provided."
    )

    return f"""Client Requirement:
{client_requirement}

Engineer Proposed Solution:
{engineer_solution}

Template Context:
{template_section}
"""


async def generate_structured_proposal(
    document_text: str,
    *,
    client: StructuredOpenRouterClient | None = None,
) -> dict:
    """
    Generate a structured Prologic proposal JSON using RAG-grounded OpenRouter calls.

    Loads the official knowledge base into the system prompt before every request.
    """
    normalized_text = (document_text or "").strip()
    if not normalized_text:
        raise AIGenerationError("document_text is required to generate a proposal.")

    pre_extracted = extract_requirements_from_text(normalized_text)
    system_prompt = build_rag_system_prompt(normalized_text)
    presales_context = build_presales_analysis_context(normalized_text)
    system_prompt = f"{system_prompt}\n\n{presales_context}"
    user_prompt = build_structured_proposal_user_prompt()
    openrouter_client = client or get_structured_openrouter_client()

    logger.info(
        "AI prompts built (system_chars=%d, user_chars=%d, input_chars=%d, classification=%s)",
        len(system_prompt),
        len(user_prompt),
        len(normalized_text),
        pre_extracted.get("employees"),
    )
    logger.debug("AI system prompt preview: %s", system_prompt[:500])
    logger.debug("AI user prompt preview: %s", user_prompt[:500])

    try:
        result = await openrouter_client.generate_structured_response(
            user_prompt=user_prompt,
            response_model=StructuredProposal,
            system_prompt=system_prompt,
        )
    except HTTPException as exc:
        logger.error("OpenRouter HTTP error during proposal generation: %s", exc.detail)
        raise AIGenerationError(str(exc.detail)) from exc
    except AIGenerationError:
        raise
    except Exception as exc:
        logger.exception("Structured proposal generation failed")
        raise AIGenerationError(f"AI proposal generation failed: {exc}") from exc

    logger.info("Structured proposal validated by schema: title=%r", result.title)
    export_data = merge_ai_output_with_template(result.to_export_dict())
    logger.info("Proposal merged with template defaults")
    export_data = enrich_proposal_presales_analysis(
        export_data,
        document_text=normalized_text,
        pre_extracted=pre_extracted,
    )
    export_data = enrich_proposal_recommendations(export_data)
    export_data = await enrich_proposal_with_project_scope(
        export_data,
        normalized_text,
        client=openrouter_client,
    )
    logger.info("Proposal post-processing complete (keys=%d)", len(export_data))
    return export_data


async def generate_technical_offer(
    client_requirement: str,
    engineer_solution: str,
    template_context: str | None = None,
    *,
    client: object | None = None,
) -> dict[str, str | dict[str, str]]:
    """
    Generate a structured professional technical offer using RAG + OpenRouter.

    The Prologic knowledge base is loaded into the system prompt before the API call.
    """
    requirement, solution = validate_generation_inputs(
        client_requirement,
        engineer_solution,
    )

    user_request = build_user_request_text(
        client_requirement=requirement,
        engineer_solution=solution,
        template_context=template_context,
    )
    system_prompt = build_rag_system_prompt(user_request)

    user_prompt = f"""{build_structured_proposal_user_prompt()}

Also return JSON matching this schema:
{{
  "title": "string",
  "sections": {{
    "context": "string",
    "requirements": "string",
    "solution": "string",
    "architecture": "string",
    "implementation": "string",
    "deployment": "string",
    "deliverables": "string",
    "timeline": "string",
    "maintenance": "string",
    "conclusion": "string"
  }}
}}
"""

    logger.info(
        "Generating RAG-grounded technical offer (requirement_chars=%d, solution_chars=%d)",
        len(requirement),
        len(solution),
    )

    generated_text = await generate_ai_response(user_prompt, system_prompt=system_prompt)
    try:
        parsed_data = parse_ai_json_response(generated_text)
        result = TechnicalOfferResponse.model_validate(parsed_data)
    except AIGenerationError:
        raise
    except Exception as exc:
        logger.error(
            "Technical offer JSON failed schema validation. raw_response=%s",
            generated_text,
        )
        raise AIGenerationError("Invalid AI JSON output") from exc

    logger.info("Technical offer generated successfully: title=%r", result.title)
    return result.to_dict()
