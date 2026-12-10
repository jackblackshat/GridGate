# Implementation checklist

Updated with each phase. "Done" means implemented **and** tested.

## Phase 0: Repository inspection and specification
- [x] Inspected repository (initial commit contained only a one-line README; nothing to retain)
- [x] Architecture and implementation plan (`docs/ARCHITECTURE.md`)
- [x] Source availability notes (`DATA_SOURCES.md`)

## Phase 1: Open-source foundation
- [x] Backend (FastAPI) and frontend (Next.js) scaffold
- [x] Docker Compose (PostgreSQL + API + web), config validated; image build runs in CI
- [x] SQLite default for manual installs; PostgreSQL verified against a local Postgres 16
- [x] Alembic migrations (applied automatically at start-up)
- [x] `.env.example`, `.gitignore`, demo mode
- [x] LICENSE (Apache-2.0), NOTICE, CITATION.cff, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, DATA_SOURCES, THIRD_PARTY_NOTICES
- [x] GitHub Actions CI, Dependabot, issue/PR templates

## First vertical slice (parts of Phases 3, 5, 7)
- [x] Project registry: create, edit, delete, list (API + UI)
- [x] Configurable 15-stage lifecycle with milestone status per project
- [x] Development cost ledger (incurred / committed / planned, refundable) and capital-at-risk
- [x] Monthly financial engine: development, construction, revenue (merchant / contracted / hybrid), opex, optional tax, CFADS
- [x] Debt sizing: DSCR, LLCR, LTC (iterative), user cap; sculpted and level amortisation
- [x] IDC, fees, DSRA, lock-up, equity cures, waterfall
- [x] Project / equity IRR (XIRR), NPV (XNPV), MOIC, LLCR, PLCR
- [x] Development-stage valuation (two-branch, probability applied once), max acquisition price
- [x] Base / upside / downside cases, delay sensitivity (6/12/18 months), tornado
- [x] Immutable model versions with field-level change log and audit trail
- [x] Formula-driven Excel model with model checks; LibreOffice recalculation test matches Python
- [x] CSV exports (monthly model, project comparison)
- [x] 10 synthetic demo projects across stages, labelled in every view and export
- [x] UI: Overview, Project Portfolio, Project detail (tabs), Development Finance, Underwriting, Reports, Data, Settings
- [x] Explanation panels on key metrics

## Phase 2: Data pipeline
- [ ] Inspect LBNL Queued Up 2026 workbook and codebook; build data dictionary from the real schema
- [ ] LBNL importer (checksums, vintage, validation report, failed-row store, source + internal IDs)
- [ ] ERCOT manual CSV/XLSX importers (interconnection status, settlement point prices)
- [ ] Import history and data quality UI

## Phase 3: Grid intelligence
- [ ] Queue descriptive statistics with explicit denominators and cohorts
- [ ] Project ↔ queue record linkage; document metadata register
- [ ] MapLibre map

## Phase 4: Survival analysis
- [ ] Kaplan-Meier, Aalen-Johansen, cohort baseline, temporal backtests, calibration
- [ ] Replace illustrative P(COD) with a documented baseline estimate (kept overridable)

## Phase 6: Risk and capital allocation
- [ ] Monte Carlo with distributions, correlations (PSD check) and seeds
- [ ] MILP portfolio selection, CVaR optimisation, allocation comparisons

## Phase 7: Reporting
- [x] Excel model, CSV exports, model version history
- [ ] Investment memorandum generated from saved model data
- [ ] Investment committee presentation

## Phase 8-9: Production quality and release
- [ ] Cash sweep, grace periods, floating rates, refinancing
- [ ] Authentication (if ever exposed beyond localhost)
- [ ] Accessibility audit, responsive layouts, README screenshots refresh, v0.1.0 tag
