# Architecture

```
Browser ── Next.js (TypeScript, Tailwind, TanStack Table, Plotly)
              │  same-origin /api/* rewritten to the backend
              ▼
         FastAPI (Pydantic validation, OpenAPI at /docs)
              │
   ┌──────────┼───────────────────────────────┐
   │ api/projects.py   api/models.py   api/system.py
   │        │                 │
   │   services.py (ledger, demo, overview, audit, serialization)
   │        │                 │
   │        │        finance/ (canonical engine)
   │        │          assumptions.py  timeline.py  operations.py
   │        │          engine.py (sizing, funding, waterfall, returns, checks)
   │        │          sensitivities.py  returns.py
   │        │                 │
   │        │        exports/excel.py (formula workbook)
   └────────┴─────────┬───────┘
                      ▼
       SQLAlchemy 2 + Alembic ── SQLite (manual) / PostgreSQL (Docker)
```

Principles:

* **One calculation engine.** All numbers come from `gridgate.finance`. The UI formats values only. The
  workbook re-implements the model in formulas and is cross-checked against the engine.
* **Immutable model versions.** Editing assumptions creates a new version; runs are stored with the engine
  version and check results. Every change is in `audit_logs`.
* **Local-first.** No external calls at runtime, no telemetry, ports bound to localhost.
* **Honest scope.** Unbuilt modules are labelled "planned" and show no numbers.

Database tables (v0.1): `projects`, `development_costs`, `milestones`, `model_versions`, `model_runs`,
`audit_logs`. Queue-data tables arrive with the Phase 2 importers, keeping raw imported rows separate
from normalised analytical records.

## Key API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Status, engine version, database dialect |
| GET | `/api/overview` | Portfolio dashboard data |
| GET/POST | `/api/projects` | List / create projects |
| GET/PUT/DELETE | `/api/projects/{id}` | Project detail, update, delete (cascades) |
| GET/POST | `/api/projects/{id}/costs` | Development cost ledger |
| GET | `/api/projects/{id}/capital-at-risk` | Ledger-based capital position |
| GET/PATCH | `/api/projects/{id}/milestones[/{mid}]` | Lifecycle milestones |
| GET | `/api/projects/{id}/assumptions-template` | Starting assumptions with provenance |
| GET/POST | `/api/projects/{id}/model-versions` | List / create-and-run model versions |
| POST | `/api/model-versions/preview` | Run unsaved assumptions |
| POST | `/api/model-versions/{id}/run` | Re-run a saved version |
| GET | `/api/model-versions/{id}/results` | Latest results (monthly arrays optional) |
| POST | `/api/model-versions/{id}/what-if` | Unsaved adjustment on a saved version |
| POST | `/api/model-versions/{id}/scenarios` | Cases, delay sensitivity, tornado |
| GET | `/api/model-versions/{id}/export.xlsx` | Formula-driven Excel model |
| GET | `/api/model-versions/{id}/monthly.csv` | Monthly model as CSV |
| GET | `/api/portfolio/comparison.csv` | Project comparison CSV |
| POST | `/api/demo/load`, `/api/demo/reset` | Synthetic demo data |
| GET | `/api/audit-log` | Activity log |
| GET | `/api/data/sources` | Data source catalogue and licences |
