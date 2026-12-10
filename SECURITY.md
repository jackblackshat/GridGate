# Security policy

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's **Report a vulnerability** button
(Security → Advisories) on this repository. Do not open a public issue for security problems.
Include steps to reproduce and the affected version. You should receive an acknowledgement within
7 days.

## Supported versions

Only the latest release on `main` receives fixes while the project is pre-1.0.

## Local data security

GridGate is local-first:

* Project data is stored in your local database (SQLite file at `backend/data/gridgate.db`, or the
  `gridgate_db` Docker volume). Nothing is sent to external services, and there is no telemetry.
* Docker Compose publishes ports on `127.0.0.1` only. The API has **no authentication** in v0.1, so do
  not expose it to a network you do not control.
* Confidential documents are never uploaded anywhere; v0.1 stores document metadata only.

## Secret handling

* Never commit `.env`. Only `.env.example` (with local-only placeholder values) is tracked.
* Change `POSTGRES_PASSWORD` in `.env` if your machine is shared.
* Enable GitHub secret scanning and push protection on your fork.

## Deleting data

* One project: `DELETE /api/projects/{id}` (cascades to its costs, milestones, models and runs).
* Everything (manual install): stop the API and delete `backend/data/`.
* Everything (Docker): `docker compose down -v`.
