# Third-party notices

GridGate depends on the following open-source packages. They are installed from their registries and are
not vendored into this repository. Each is governed by its own licence; versions are pinned by
`backend/pyproject.toml` and `frontend/package-lock.json`.

## Backend (Python)

| Package | Licence |
|---|---|
| FastAPI | MIT |
| Uvicorn | BSD-3-Clause |
| Pydantic | MIT |
| SQLAlchemy | MIT |
| Alembic | MIT |
| psycopg | LGPL-3.0 |
| NumPy | BSD-3-Clause |
| SciPy | BSD-3-Clause |
| pandas | BSD-3-Clause |
| XlsxWriter | BSD-2-Clause |
| python-multipart | Apache-2.0 |
| pytest, httpx, openpyxl, ruff, mypy (development only) | MIT / BSD / MIT / MIT / MIT |

## Frontend (JavaScript)

| Package | Licence |
|---|---|
| Next.js | MIT |
| React, React DOM | MIT |
| TanStack Table | MIT |
| plotly.js (basic dist) | MIT |
| Tailwind CSS | MIT |
| TypeScript | Apache-2.0 |
| ESLint, Prettier (development only) | MIT |

## Tooling

* LibreOffice (optional, test-time only) is used headless to recalculate exported workbooks. It is not
  distributed with GridGate. Licence: MPL-2.0.

Licence identifiers were recorded from the packages' published metadata at the time of writing; consult
each project for the authoritative terms.

## Data

No third-party data is bundled. See [DATA_SOURCES.md](DATA_SOURCES.md).
