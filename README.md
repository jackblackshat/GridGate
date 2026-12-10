# GridGate

## Run with Claude

Copy this prompt to Claude to get started:

```
Clone and run GridGate locally:
1. git clone https://github.com/jackblackshat/GridGate.git && cd GridGate
2. cp .env.example .env
3. Start backend: cd backend && python -m venv .venv && source .venv/bin/activate && pip install -e . && uvicorn gridgate.main:app --port 8000
4. Start frontend (new terminal): cd frontend && npm ci && npm run dev
5. Open http://localhost:3000

Or with Docker: docker compose up --build
```

---

**BESS Development Risk & Capital Allocation Platform**, open-source software for evaluating
utility-scale battery storage development projects: development capital at risk, project-finance
underwriting, debt sizing, development-stage valuation and (planned) interconnection-risk analytics
and portfolio capital allocation.

> **Status: v0.1, the first working vertical slice.** The financial engine, underwriting workflow, Excel model
> and synthetic demo work end to end and are tested. Queue-data import, survival analysis, Monte Carlo and
> portfolio optimisation are **planned** and are clearly labelled as such in the app. See
> [docs/IMPLEMENTATION_CHECKLIST.md](docs/IMPLEMENTATION_CHECKLIST.md).

![Overview](docs/screenshots/overview.png)

## Why

The central question GridGate is built around:

> *Given the evidence available today, which projects deserve the next dollar of development capital, and how
> does the answer change when development, grid connection and operating assumptions change?*

It connects development progress, development spend, project-finance economics and valuation in one
transparent, local-first workflow. It is a research and decision-support tool. Investment, tax and legal decisions and interconnection studies remain with qualified professionals. See [docs/SCOPE_AND_ALTERNATIVES.md](docs/SCOPE_AND_ALTERNATIVES.md).

## Features (v0.1)

| Area | What works today |
|---|---|
| Project registry | Create, edit, delete projects; 15-stage configurable lifecycle; milestone tracking |
| Development finance | Cost ledger (incurred / committed / planned, refundable); capital deployed, remaining, loss if withdrawn, capital to next milestone |
| Financial engine | Monthly model: development, construction, merchant / contracted / hybrid revenue, opex, optional tax, CFADS |
| Debt | Sizing as the lowest of DSCR, LLCR, loan-to-cost and a user cap; sculpted or level amortisation; IDC; fees; DSRA; lock-up; equity cures |
| Returns | Project & equity IRR (XIRR), NPV (XNPV), MOIC, min/avg DSCR, LLCR, PLCR |
| Valuation | Development-stage risk-adjusted NPV (probability applied once), max acquisition price at a hurdle |
| Sensitivities | Base / upside / downside cases, 6/12/18-month delay, tornado, each a full engine re-run |
| Underwriting | Edit assumptions, preview unsaved, save immutable versions with field-level change log, compare versions |
| Excel export | ~19,000-formula workbook: assumptions with provenance, monthly model, debt sizing, sources & uses, returns, model checks |
| Audit | Activity log of every project, cost, model and export change |
| Demo | 10 synthetic projects across stages, labelled synthetic everywhere |

Every metric has an explanation panel (basis, conventions, binding constraint), and every model run carries
13 reconciliation checks.

<p>
<img src="docs/screenshots/financials.png" width="49%" alt="Project financials" />
<img src="docs/screenshots/risk.png" width="49%" alt="Scenarios and sensitivities" />
</p>

## Quick start (Docker)

Prerequisites: Docker with Compose v2.

```bash
git clone https://github.com/jackblackshat/GridGate.git
cd GridGate
cp .env.example .env
docker compose up --build
```

Open **http://localhost:3000**. The API and its OpenAPI docs are at **http://localhost:8000/docs**.
On first start the database is migrated and the 10 synthetic demo projects are loaded (set
`GRIDGATE_DEMO_MODE=false` in `.env` to start empty). No API keys, subscriptions or external services are
needed.

## Manual installation

Prerequisites: Python 3.12+, Node.js 22+. Optional: LibreOffice (for the workbook recalculation tests).

```bash
# 1. Backend (SQLite by default, stored in backend/data/gridgate.db)
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
uvicorn gridgate.main:app --port 8000

# 2. Frontend (new terminal)
cd frontend
npm ci
npm run build && npm run start      # or: npm run dev
```

Open http://localhost:3000. The frontend proxies `/api/*` to `BACKEND_URL` (default `http://127.0.0.1:8000`).

**Database initialisation** is automatic: Alembic migrations run when the API starts. To run them by hand:
`cd backend && alembic upgrade head`. To use PostgreSQL instead of SQLite, set
`DATABASE_URL=postgresql+psycopg://user:pass@host:5432/gridgate`.

## Using GridGate

1. **Overview**: portfolio totals, development capital at risk, flags, next milestones.
2. **Project Portfolio**: sortable comparison table; select rows and export CSV; create a project.
3. **Project page**: tabs for overview, development ledger and milestones, financials, credit, risk
   (cases, delay, tornado) and history (versions, activity log).
4. **Project Underwriting**: pick a project and version, edit core assumptions, *Preview (unsaved)* runs the
   backend engine without saving, *Save as new version* stores an immutable version and runs it. Projects
   without a model start from a template whose ATB-derived values carry provenance and whose other values are
   flagged as illustrative placeholders.
5. **Reports**: Excel model, monthly CSV, Investment Memo (PDF) and IC Presentation (PPTX) per project.

### Financial model execution via the API

```bash
# run a saved model version
curl -X POST localhost:8000/api/model-versions/1/run
# results (omit monthly arrays)
curl "localhost:8000/api/model-versions/1/results?include_monthly=false"
# scenarios, delay sensitivity and tornado
curl -X POST localhost:8000/api/model-versions/1/scenarios
```

### Excel export

`GET /api/model-versions/{id}/export.xlsx` (or the *Export Excel model* button). The workbook recalculates the
entire monthly model with formulas from the *Assumptions* sheet (blue = input, black = formula, green = link,
bold navy on grey = engine-solved input). The senior debt amount and construction equity are passed from the engine
because interest during construction and loan-to-cost depend on the debt itself; the *Model Checks* sheet
re-derives every debt constraint and confirms the input equals the lowest one, and compares workbook results
with the Python engine.

The workbook is generated without cached values; open it in Excel or LibreOffice Calc to calculate. The test
suite recalculates exported workbooks in LibreOffice and asserts every cross-check is OK (project NPV, equity
IRR, DSCR, debt, sources = uses…).

### Data import

No third-party dataset is bundled. LBNL *Queued Up* and ERCOT importers are planned for Phase 2 and will be
written against the published codebooks. See [DATA_SOURCES.md](DATA_SOURCES.md) for licences, vintages
and attribution.

## Testing

```bash
cd backend && pytest -q          # 38 tests: engine invariants, hand calcs, API workflow, Excel recalculation
ruff check . && mypy gridgate
cd ../frontend && npm run lint && npx tsc --noEmit && npm run build
```

Tests use synthetic fixtures only; no external data or network access is required. The workbook tests are
skipped when LibreOffice is not installed.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Frontend shows "fetch failed" / 500 on `/api` | The backend is not running or `BACKEND_URL` is wrong. Check `curl localhost:8000/api/health`. |
| Port 3000 or 8000 in use | Stop the other process or change the port mapping in `docker-compose.yml`. |
| Excel shows zeros | Enable automatic calculation (Formulas → Calculation Options → Automatic) or press F9. |
| `test_workbook_recalculates…` skipped | Install LibreOffice (`soffice` on PATH). |
| Changed schema locally and start-up fails | `cd backend && alembic upgrade head`; for a throwaway DB delete `backend/data/`. |

## Resetting and deleting local data

* Reset demo projects only (keeps your projects): *Data Management → Reset demo projects*, or
  `curl -X POST localhost:8000/api/demo/reset`.
* Delete one project and everything attached: `curl -X DELETE localhost:8000/api/projects/{id}`.
* Delete everything: manual install, stop the API and remove `backend/data/`; Docker, `docker compose down -v`.

## Privacy

Local-first: no telemetry, no external calls at runtime, ports bound to `127.0.0.1`, documents never
uploaded. The API has no authentication in v0.1, so do not expose it publicly. See [SECURITY.md](SECURITY.md).

## Methodology and limitations

Full conventions and formulas: [docs/METHODOLOGY.md](docs/METHODOLOGY.md). Key limitations of v0.1:

* Probability of COD is an explicit **input**; it is not yet estimated from queue data.
* Single senior facility; no cash sweep, grace period, floating rate or refinancing yet.
* Tax is simplified (unlevered, straight-line, no credits) and off by default.
* No dispatch model: merchant revenue must be supplied as a net forecast.
* Monte Carlo, portfolio optimisation and queue analytics are not built yet.
* Results are model estimates from stated assumptions, not appraisals, not bankability opinions, and not
  investment, tax or legal advice.

## Roadmap

Phase 2 data pipeline (LBNL, ERCOT) → Phase 3 grid intelligence → Phase 4 survival analysis → Phase 6 Monte
Carlo and portfolio allocation → Phase 7 memo and IC deck → Phase 8-9 hardening and release.
Details: [docs/IMPLEMENTATION_CHECKLIST.md](docs/IMPLEMENTATION_CHECKLIST.md),
architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Contributing, citation and licence

* Contributions welcome: [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
* Citation: [CITATION.cff](CITATION.cff).
* Code: [Apache License 2.0](LICENSE). Data keeps its own licence: [DATA_SOURCES.md](DATA_SOURCES.md),
  [NOTICE](NOTICE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
