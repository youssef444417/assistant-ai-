# Prologic AI Technical Offer Generator

An internship project for **Prologic Tunisia** that helps presales engineers produce technical offers faster and more consistently. The application reads a client's **cahier des charges** (PDF, DOCX, or TXT), combines it with engineer-supplied input, and uses AI to generate the **variable sections** of a technical proposal—while preserving the company's official Word template structure and visual style. Static boilerplate (for example Section 1 company content) stays untouched; only targeted sections such as **Scoop du projet** and the **Équipe dédiée** table are filled at export time.

---

## Prerequisites

| Tool | Version |
|------|---------|
| **Python** | 3.11+ recommended (3.10+ should work; project tested on 3.14) |
| **Node.js** | 18+ recommended (Vite 5 / React 18 frontend) |
| **npm** | Comes with Node.js |

You also need an [OpenRouter](https://openrouter.ai/) API key for AI generation.

---

## Backend setup

All backend commands are run from the `backend/` directory.

### 1. Create and activate a virtual environment

```bash
cd backend
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the example file and edit it with your values:

```bash
cp .env.example .env
```

| Variable | Purpose |
|----------|---------|
| `OPENROUTER_API_KEY` | API key for OpenRouter LLM calls (required for generation) |
| `OPENROUTER_MODEL` | Model slug (default: `google/gemma-3-27b-it`) |
| `DATABASE_URL` | SQLite connection string (default: `sqlite:///./data/app.db`) |
| `DEBUG` | Verbose logging when `True` |
| `JWT_SECRET_KEY` | Secret used to sign access tokens |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime in minutes |
| `DEFAULT_ADMIN_EMAIL` | Bootstrap administrator email |
| `DEFAULT_ADMIN_PASSWORD` | Bootstrap administrator password |
| `DEFAULT_ADMIN_FULL_NAME` | Bootstrap administrator display name |

Optional (see `app/config.py` for defaults): `CORS_ORIGINS`, `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB`, `AUTH_DISABLED`.

### 4. Initialize the database and seed the admin user

Tables are created automatically on first server startup (`init_db()` in the app lifespan). To seed the default administrator explicitly:

```bash
# From backend/
npm run seed
# or
python scripts/seed_admin.py
# or
python -m db
```

Seeding is **idempotent**—it skips creation if the admin email already exists (`db/seed.py`).

### 5. Start the API server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API root: `http://localhost:8000/`
- OpenAPI docs: `http://localhost:8000/docs`

---

## Frontend setup

From the `frontend/` directory:

```bash
cd frontend
npm install
npm run dev
```

The Vite dev server defaults to `http://localhost:5173`. Set `VITE_API_BASE` in `frontend/.env` if the backend runs on a different host/port.

### Production build

```bash
npm run build
```

Output is written to `frontend/dist/`.

---

## Running tests

From `backend/` with the virtual environment active:

```bash
# Full test suite (unittest — used by this project)
python -m unittest discover -s tests -p "test_*.py" -v

# Single end-to-end integration test
python -m unittest tests.test_e2e_proposal_flow -v

# Optional: if you install pytest (pip install pytest)
pytest tests/ -v
```

**`test_e2e_proposal_flow.py`** exercises the real FastAPI app end-to-end: document upload and text extraction, presales missing-field detection on stored text, authenticated proposal generation (OpenRouter mocked), export, and DOCX verification that **Scoop du projet** and **Équipe dédiée** are filled while Section 1 static Prologic content is preserved.

---

## Project structure

```
assistant ai/
├── backend/
│   ├── ai/                 # OpenRouter HTTP client and prompt assets (system.md, schemas)
│   ├── api/                # FastAPI routers (v1 auth, documents, proposals, dashboard, …)
│   ├── app/                # Application factory, settings, in-memory proposal store adapter
│   ├── core/               # Security (JWT/bcrypt), exceptions, JSON normalizers, logging
│   ├── db/                 # SQLAlchemy engine, migrations via init_db(), seed helpers
│   ├── docs/               # Backend pipeline and architecture notes
│   ├── knowledge_base/     # RAG source markdown extracted from Prologic templates
│   ├── models/             # SQLAlchemy ORM models (users, proposals, documents, activity)
│   ├── schemas/            # Pydantic request/response contracts
│   ├── scripts/            # Maintenance scripts (admin seed, logo embedding)
│   ├── services/           # Business logic: AI, documents, presales, PDF/DOCX export, storage
│   ├── static/             # Bundled static assets (e.g. Prologic logo for PDF export)
│   ├── storage/            # Runtime files: uploads, generated PDFs, filled DOCX proposals
│   ├── templates/          # Master Word template (prologic_master.docx)
│   └── tests/              # Unit and integration tests (+ fixtures/)
│
└── frontend/
    └── src/
        ├── assets/         # Images and static frontend assets
        ├── components/     # React UI (wizard, dashboard, history, presales review, …)
        │   └── ui/         # Shared UI primitives (dialogs, spinners, empty states)
        ├── services/       # Axios API client and proposal/upload helpers
        ├── styles/         # Shared enterprise polish CSS
        └── utils/          # Client-side presales validation, status badges, formatting
```

---

## Core workflow (Proposal Wizard)

The primary user flow is the guided **Proposal Wizard** (`frontend/src/components/ProposalWizard.jsx`), launched from the dashboard **Generate Proposal** action.

| Step | What happens |
|------|----------------|
| **1 — Upload** | Engineer uploads the cahier des charges (PDF/DOCX/TXT). The backend extracts text via `POST /api/v1/documents/upload` and shows extraction stats. Unreadable files return a clear error; the wizard does not advance. |
| **2 — Review & engineer input** | `PresalesValidation` displays automated missing-information analysis from the extracted requirements. The engineer enters a **proposed solution summary** and optionally a **dedicated team** list (name, email, phone). Only the solution summary is required to continue. |
| **3 — Preview** | On **Next**, the app calls `POST /generate-proposal` with the extracted text plus engineer summary. The AI returns a full structured proposal including **`project_scope`** (« Scoop du projet »). The engineer can edit the scope text and use **Regenerate scope** to request a new version. A read-only preview shows the team table that will be inserted into the DOCX. |
| **4 — Export** | On confirm, `POST /api/v1/proposals/export-pdf` generates a PDF, fills the Word template (**Scoop du projet** + **Équipe dédiée**), and links both to the saved proposal. The engineer can download PDF/DOCX or open proposal history. |

For a detailed backend sequence diagram and service call order, see [`backend/docs/pipeline_overview.md`](backend/docs/pipeline_overview.md).

---

## Default login (after seed)

| Field | Default value (from `.env.example`) |
|-------|-------------------------------------|
| Email | `admin@prologic.com` |
| Password | `Admin@12345` |

Change these in production.

---

## Run with Docker

For a local demo without installing Python/Node on the host, use Docker Compose from the **project root**.

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine + Compose plugin)
- A configured `backend/.env` file — copy from the example first:

```bash
cp backend/.env.example backend/.env
# Edit backend/.env and set OPENROUTER_API_KEY (and JWT_SECRET_KEY for production demos)
```

### Start both services

```bash
docker compose up --build
```

| Service | URL | Notes |
|---------|-----|-------|
| **Frontend** | http://localhost:5173 | Nginx serves the Vite production build |
| **Backend API** | http://localhost:8000 | FastAPI + OpenAPI docs at `/docs` |

The SQLite database (`backend/data/app.db`) and generated files (`backend/storage/`) are mounted as volumes so they persist across container restarts.

### Build-time API URL

The frontend image bakes in `VITE_API_BASE` at build time (see `frontend/src/services/api.js`). The default in `docker-compose.yml` is `http://localhost:8000` because the browser runs on your machine and reaches the API via the published host port—not the internal Docker service name `backend`.

To change it, edit the `VITE_API_BASE` build arg under `frontend.build.args` and rebuild:

```bash
docker compose build frontend
docker compose up
```

### Stop

```bash
docker compose down
```
