# Contributing to GridGate

Thank you for helping. GridGate puts **financial correctness before interface polish**: a change that
looks good but alters a number without a test will not be merged.

## Local setup

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn gridgate.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm ci
npm run dev        # http://localhost:3000 (proxies /api to :8000)
```

Optional: install LibreOffice so the workbook recalculation tests run (they are skipped otherwise).

## Coding standards

* Python 3.12+, type hints everywhere; `ruff check .` and `mypy gridgate` must pass.
* TypeScript strict; `npm run lint`, `npx tsc --noEmit` and `npx prettier --check .` must pass.
* All financial calculations live in `backend/gridgate/finance/`. The frontend only formats values
  returned by the API.
* Document non-obvious financial conventions in code comments and in `docs/METHODOLOGY.md`.
* Never fabricate data. Use the synthetic generator for examples and label anything illustrative.
* Do not commit third-party datasets unless their licence allows redistribution and `DATA_SOURCES.md`
  is updated.

## UI conventions

* Palette: midnight navy (`#0b1a33`) and cloud white (`#f3f5f8`). Electric lime (`#c6f135`) is reserved for
  very small markers only: the logo glyph, the active navigation item, the active tab and the synthetic tag.
* Muted brick (`#9c3626`) for negative values and ochre (`#8a5f10`) for warnings. No other hues.
* Fonts: IBM Plex Sans and IBM Plex Mono (self-hosted via `@fontsource`; no runtime font requests).
* Square corners, flat bordered surfaces, no shadows, gradients, hover effects or animation. These are
  enforced globally in `frontend/app/globals.css`.
* Key figures sit in ruled strips (`.figures`), not cards. Avoid rows of three identical cards.
* No icon libraries, emoji, decorative backgrounds or skeleton loaders.
* Copy: plain statements; avoid em dashes and "it's not X, it's Y" constructions.

## Tests

```bash
cd backend && pytest -q
```

Financial changes need either an invariant test (reconciliation, sources = uses, debt repaid…) or a
hand-calculated expected value. Excel changes must keep `test_workbook_recalculates_to_python_results`
green.

## Pull requests

1. Open an issue first for anything larger than a small fix.
2. Keep PRs focused; update docs and the implementation checklist (`docs/IMPLEMENTATION_CHECKLIST.md`).
3. Fill in the PR template checklist.

## Reporting issues

Use the bug template. For a wrong number, give the model version, the metric, the value shown, the value
you expected and how you calculated it, using synthetic data only.
