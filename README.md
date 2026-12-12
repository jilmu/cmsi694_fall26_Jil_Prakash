# cmsi694_fall26_Jil_Prakash
Visa_Path

# VisaPath

AI-powered multi-agent visa guidance platform. Scrapes official government immigration sites nightly, stores structured data in PostgreSQL with pgvector, and uses Claude as a conversational LLM that answers **only** from database data — never from training knowledge.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, LangGraph, Celery |
| LLM | Anthropic Claude (claude-sonnet-4-6) with tool calling + prompt caching |
| Database | PostgreSQL 16 + pgvector |
| Scraping | Playwright + BeautifulSoup4 |
| PDF | pdfplumber + PyMuPDF |
| Cache/Queue | Redis 7 |
| Embeddings | OpenAI text-embedding-3-small |
| Frontend | Next.js 14 (App Router) + Tailwind CSS + TypeScript |
| Containers | Docker + Docker Compose |

## Quick Start

```bash
# 1. Copy and fill environment variables
cp .env.example .env
# Edit .env — add your ANTHROPIC_API_KEY and OPENAI_API_KEY

# 2. Start all services
docker compose up --build

# 3. Run DB migrations
docker compose exec backend alembic upgrade head

# 4. (Optional) Trigger initial scrape manually
docker compose exec celery-worker celery -A tasks.celery_app call tasks.scheduled.full_scrape
```

Open http://localhost:3000 for the UI, http://localhost:8000/docs for API docs.

## Services

| Service | Port | Description |
|---|---|---|
| frontend | 3000 | Next.js UI |
| backend | 8000 | FastAPI + WebSocket |
| postgres | 5432 | PostgreSQL 16 + pgvector |
| redis | 6379 | Cache + Celery broker |
| celery-worker | — | Background task processor |
| celery-beat | — | Scheduled task scheduler |

## Architecture

```
User → Next.js → FastAPI WebSocket → LangGraph Orchestrator
                                          ├── IntentClassifier
                                          ├── VisaCounselor (Claude + tool calling)
                                          │     ├── search_visa_db
                                          │     ├── check_eligibility
                                          │     ├── get_doc_checklist
                                          │     ├── semantic_search
                                          │     ├── compare_visas
                                          │     ├── analyze_rejection
                                          │     ├── get_timeline
                                          │     ├── draft_letter
                                          │     └── save_to_profile
                                          └── MemoryAgent (Redis + Postgres)

Celery Beat → Nightly Scrapers
               ├── USAScraperAgent  (travel.state.gov)
               ├── CanadaScraperAgent (ircc.canada.ca)
               ├── UKScraperAgent (gov.uk)
               └── AustraliaScraperAgent (immi.homeaffairs.gov.au)
                     ↓
               Parsers (HTML, PDF, Table, ChangeDetector)
                     ↓
               Organisers (SchemaNormalizer, Embedder)
                     ↓
               PostgreSQL + pgvector
```

## Key Design Decisions

1. **DB-only answers**: Claude always calls `search_visa_db()` first. It never states fees/rules from training data.
2. **Prompt caching**: System prompt uses `cache_control` for cost efficiency.
3. **Tool calling loop**: Claude → tool calls → execute → results back → repeat until done.
4. **Embeddings**: Every visa record has a 1536-dim vector for semantic search.
5. **Change detection**: Field-level diffs logged to `changelog` table with severity.

## Development

```bash
# Backend only (local Python)
cd backend
pip install -r requirements.txt
uvicorn main:app --reload

# Frontend only
cd frontend
npm install
npm run dev

# Load the F-1 and H-1B requirements datasets, then embed them (and the visa catalog) for the assistant
cd backend && python -m scripts.load_requirements && python -m scripts.embed_requirements

# Run every test (citation check + backend + frontend flow tests)
make test

# Data upkeep: flag stale entries, and check every cited page still loads (not run in CI)
cd backend && python -m scripts.check_citations --strict-freshness && python -m scripts.check_links
```

### Deployment and final docs (Sprint 5)

- [Deployment guide](docs/deployment.md): Render Blueprint ([`render.yaml`](render.yaml)), Docker, smoke test (`python3 scripts/smoke_test.py --api … --web …`)
- [Pipeline diagram](docs/pipeline.md): the LangGraph graph with each stage's fallback
- [Evaluation](docs/eval/improvements.md): accuracy and groundedness reports, before and after fixes (latest: 34 questions, 100%, [polish.md](docs/eval/polish.md))
- [Demo script](docs/demo-script.md): the final walkthrough

### AI assistant (Sprint 4)

`/chat`: describe your situation in plain words → clarifying questions → visa match → follow-up questions answered only from cited official sources, with one-tap answers and a helpful/not helpful control. See [docs/assistant.md](docs/assistant.md).

`/visas`: every common U.S. visa (work, study, exchange, visit, family, green cards) with who it's for, key requirements and its official page. See [docs/visa-catalog.md](docs/visa-catalog.md).

### Non-AI results path (Sprint 3)

Intake form → `POST /api/intake` → redirect to `/results/{id}` → `GET /api/match/{id}` (rule-based, see [docs/matching-rules.md](docs/matching-rules.md)) → `GET /api/requirements/{visa}` (cached) → cited checklist, or a "what's missing" page that links back to the pre-filled form.

## License

MIT
