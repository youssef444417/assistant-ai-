# Proposal Generation Pipeline Overview

This document describes the **live** end-to-end flow for the Prologic AI Technical Offer Generator as implemented today: from cahier des charges upload through wizard-driven engineer input, AI generation, DOCX fill, export, and history persistence.

---

## Quick summary

| User action | HTTP endpoint | Primary module |
|-------------|---------------|----------------|
| Upload cahier des charges (PDF/DOCX/TXT) | `POST /api/v1/documents/upload` | `api/v1/documents.py` |
| Generate structured proposal + `project_scope` | `POST /generate-proposal` | `app/main.py` → `services/ai_service.py` |
| Export PDF + fill DOCX | `POST /api/v1/proposals/export-pdf` | `api/v1/proposals.py` |
| Download stored PDF | `GET /api/v1/proposals/{id}/pdf` | `api/v1/proposals.py` |
| Download filled DOCX (static mount) | `GET /storage/proposals/proposal_{id}.docx` | `app/main.py` |

The React **Proposal Wizard** (`frontend/src/components/ProposalWizard.jsx`) orchestrates upload → engineer review → scope preview → export. The legacy compose screen (paste-only text) still exists in `App.jsx` but is no longer the primary entry point.

---

## End-to-end pipeline (wizard)

```mermaid
sequenceDiagram
    participant Wizard as ProposalWizard
    participant Upload as documents/upload
    participant Presales as presales_analysis_service
    participant Gen as /generate-proposal
    participant AI as ai_service.py
    participant Store as proposals_store
    participant Export as /export-pdf
    participant DOCX as template_engine.py
    participant PDF as pdf_export_service.py

    Wizard->>Upload: POST multipart file
    Upload->>Upload: text_extraction_service
    Upload-->>Wizard: document_id, char_count (text in DB)

    Note over Wizard,Presales: Step 2 — client-side presales review + engineer fields
    Wizard->>Presales: extract_requirements_from_text (on stored text)
    Presales-->>Wizard: missing_sizing_fields, confidence hints

    Wizard->>Gen: POST document_text + engineer solution summary
    Gen->>AI: generate_structured_proposal()
    AI->>AI: enrich_proposal_presales_analysis()
    AI->>AI: generate_project_scope_section()
    Gen->>Store: save_proposal + presales snapshot
    Gen->>DOCX: export_proposal_to_docx (initial fill)
    Gen-->>Wizard: proposal JSON + project_scope + id

    Note over Wizard: Step 3 — engineer edits project_scope

    Wizard->>Export: POST proposal + team_members + proposal_id
    Export->>PDF: generate_pdf()
    Export->>Store: persist_proposal_export()
    Export->>DOCX: fill Scoop du projet + Équipe dédiée
    Export-->>Wizard: download_url, proposal_id
```

---

## Flow A — Document upload & text extraction

**Endpoint:** `POST /api/v1/documents/upload`  
**Handler:** `upload_document()` in `api/v1/documents.py`

Upload stores the source file, extracts text, and persists a `Document` row. It does **not** call the LLM.

### Service call order

1. `services/document_service.process_document_upload()`
2. `services/document_service.save_upload_file()` — validate extension/size, write to `storage/uploads/`
3. `services/text_extraction_service.extract_text_from_file()` — PDF (pypdf), DOCX (python-docx), TXT
4. `services/document_service.persist_document_record()` — SQLite `documents.extracted_text`

If extraction yields no usable text (scanned PDF, corrupted file, empty DOCX), `TextExtractionError` is raised and the upload returns **422** with a structured error—nothing proceeds to AI generation.

### Disk / DB output

| Artifact | Location |
|----------|----------|
| Uploaded source file | `backend/storage/uploads/{uuid}.{ext}` |
| Extracted text | SQLite `documents.extracted_text` (not a separate file) |

---

## Flow B — Missing-field detection (presales analysis)

There is no dedicated HTTP endpoint for presales analysis. Detection runs in two places:

1. **Before AI generation** — `services/presales_analysis_service.py`:
   - `extract_requirements_from_text()` — regex/heuristic parsing of employees, branches, bandwidth, feature flags
   - `assess_sizing_confidence()` — derives `missing_sizing_fields` (e.g. employee count, internet bandwidth)
   - `build_presales_analysis_context()` — injects hints into the LLM system prompt

2. **After AI generation** — `enrich_proposal_presales_analysis()` merges pre-extracted hints with AI output and applies confidence-based hardware rules.

The wizard surfaces this to the engineer via `PresalesValidation.jsx`, which builds a client-side review from proposal/presales data (and draft requirements from the upload).

---

## Flow C — Engineer input (wizard Step 2)

Collected in the frontend and merged into the generation/export payload:

| Field | Required | Used for |
|-------|----------|----------|
| **Proposed solution summary** | Yes | Appended to `document_text` for `POST /generate-proposal`; stored in `proposed_solution` |
| **Team members** (`name`, `email`, `phone`) | No | Passed as `team_members` at export; fills **Équipe dédiée** table. Empty list leaves the template placeholder row untouched. |

---

## Flow D — AI generation (`project_scope` + structured proposal)

**Endpoint:** `POST /generate-proposal`  
**Handler:** `generate_proposal()` in `app/main.py` (requires JWT)

**Request body:**

```json
{
  "document_text": "<extracted cahier des charges text + engineer proposed solution summary>"
}
```

### Service call order (`services/ai_service.generate_structured_proposal`)

1. `extract_requirements_from_text()` — presales pre-parse
2. `build_rag_system_prompt()` — knowledge grounding from `knowledge_base/extracted/*.md`
3. `build_presales_analysis_context()` — sizing/missing-field context block
4. `ai/client.py` → OpenRouter structured JSON (`schemas/proposal.StructuredProposal`)
5. `template_engine.merge_ai_output_with_template()` — template defaults
6. `enrich_proposal_presales_analysis()` — sizing confidence, BOM rules
7. `enrich_proposal_recommendations()` — hardware recommendations
8. **`enrich_proposal_with_project_scope()`** — French « Scoop du projet » plain text via `generate_project_scope_section()`, grounded in:
   - cahier des charges text
   - engineer input (`proposed_solution`, deliverables, assumptions, …)
   - sizing context (`missing_sizing_fields`, confidence)

9. `presales_validation_service.build_presales_validation_snapshot()` — engineering score for history
10. `proposals_store.save_proposal()` — persist JSON + metadata
11. `proposal_service.export_proposal_to_docx()` — initial DOCX copy (scope/team if present)
12. `activity_service.log_activity_for_user()` — `GENERATE_PROPOSAL`

On LLM failure (timeout, rate limit, invalid key), `AIGenerationError` propagates as **502** with `{ success: false, error: { code, message } }`.

### Disk output (generation step)

| Artifact | Location |
|----------|----------|
| Proposal JSON | SQLite `proposals.proposal_json` |
| Initial DOCX (optional) | `backend/storage/proposals/proposal_{id}.docx` |
| PDF | Not created until explicit export |

---

## Flow E — DOCX fill (template preservation)

**Module:** `services/template_engine.py`  
**Entry points:** `fill_proposal_docx()` / `generate_proposal_docx()` via `proposal_service.export_proposal_to_docx()`

The master template `templates/prologic_master.docx` is **copied**, not rebuilt. Fill logic is intentionally narrow:

| Section | Behavior |
|---------|----------|
| **Section 1** (static Prologic boilerplate) | **Never modified** — company intro, legal blocks, etc. remain as in the template |
| **Scoop du projet** | Heading located in the document; generated/edited `project_scope` text is inserted as paragraphs immediately after |
| **Équipe dédiée** | Dedicated contact table located by header row; engineer `team_members` rows replace data rows. If the list is empty, the template's existing empty placeholder row is **left unchanged** |

Team members are normalized from `team_members`, `dedicated_team`, or `equipe_dediee` on the proposal payload (`extract_team_members_from_proposal()`).

---

## Flow F — Export (PDF + final DOCX) & history

**Endpoint:** `POST /api/v1/proposals/export-pdf`  
**Handler:** `export_proposal_pdf_route()` in `api/v1/proposals.py`

The wizard sends the edited `project_scope`, `team_members`, and optional `proposal_id`.

### Service call order

1. `proposal_storage_service.get_proposal()` — attach workflow status when `proposal_id` provided
2. **`pdf_export_service.generate_pdf()`** — ReportLab PDF from structured JSON
3. **`proposal_service.persist_proposal_export()`** — link PDF path on the proposal record
4. **`export_proposal_to_docx()`** — re-fill DOCX with latest scope + team
5. Return `download_url` (`/storage/pdfs/...`) and `proposal_id`

`services/export_service.py` is a thin legacy shim that delegates to `pdf_export_service.py`.

### Disk output

| Artifact | Location | Public URL |
|----------|----------|------------|
| PDF | `backend/storage/pdfs/proposal_{id}.pdf` | `/storage/pdfs/...` |
| DOCX | `backend/storage/proposals/proposal_{id}.docx` | `/storage/proposals/...` |

Authenticated download: `GET /api/v1/proposals/{id}/pdf`.

---

## Why the AI doesn't invent missing information

Presales engineering requires **traceable assumptions**, not fabricated client facts. The pipeline enforces this through a shared placeholder convention:

- **Canonical placeholder:** `"To be confirmed with client."` (`MISSING_INFO_PLACEHOLDER` in `template_engine.py`)
- **System prompts** instruct the model to use this exact string whenever employees, branches, bandwidth, budget, or other critical sizing inputs are absent from the cahier des charges.
- **`presales_analysis_service`** marks unknown values as `"To Be Confirmed"` and lists them in `missing_sizing_fields` rather than defaulting to zero or guessed numbers.
- **`generate_project_scope_section()`** explicitly requires the placeholder in French scope text for any missing fact (e.g. WAN bandwidth not stated in the CDC).
- **Low sizing confidence** triggers preliminary-only hardware recommendations—exact SKUs are withheld until discovery closes the gaps.

The engineer reviews flagged gaps in the wizard (Step 2) and can edit the generated scope (Step 3) before anything is written into the client-facing DOCX.

---

## Alternative / legacy endpoints

| Endpoint | Pipeline | Used by wizard? |
|----------|----------|-----------------|
| `POST /api/v1/proposals/generate` | AI → save → PDF in one call | No |
| `POST /api/v1/proposals/generate-pdf` | One-shot text → PDF | No |
| Compose screen in `App.jsx` | Paste text → `/generate-proposal` | Legacy UI only |

---

## Router registration

**v1** (`api/router.py`): `health`, `auth`, `activity`, `dashboard`, `documents`, `proposals`

**Top-level** (`app/main.py`): `POST /generate-proposal`, static mounts for `/storage/pdfs`, `/storage/proposals`, `/static`

---

## Removed dead scaffolding

These empty stubs were deleted; live equivalents are listed for reference:

| Removed | Active module |
|---------|---------------|
| `ai/orchestrator.py` | `services/ai_service.py`, `services/proposal_service.py`, `services/document_service.py` |
| `ai/prompts/section_prompts.yaml` | `ai/prompts/system.md`, inline prompts in `ai_service.py` |
| `services/template_service.py` | `services/template_engine.py` |
| `api/v1/templates.py` | Template logic inside `ai_service.py` / `template_engine.py` |
| `api/v1/exports.py` | `api/v1/proposals.py` export routes |
