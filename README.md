# DocuTrust

A document management platform: organisations (workspaces), documents with file
versions, manager sign-off with an integrity badge, downloads, and team management with
invitations. Runs on synthetic data only.

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic |
| Data | PostgreSQL 16, Redis 7 |
| Deploy | Docker Compose behind Nginx and the lab TLS gateway |

## Roles

| Role | Can |
|---|---|
| Viewer (auditor) | read documents and download |
| Member (paralegal) | + upload documents and new versions |
| Manager (contracts manager) | + sign documents, delete documents, invite viewers and members |
| Owner | + change roles, invite managers |

## Run the tests

```
cd backend
../.venv/Scripts/python.exe -m pytest -q
```

## Run with Docker

```
cp .env.example .env      # fill in every secret
make build up
docker compose -f deployment/compose.yaml --env-file .env run --rm backend \
    python -m app.cli seed-demo --passwords-out /data/uploads/../demo-passwords.json
```

Demo data: two organisations (Meridian Legal, Northgate Finance) with staff and a set of
documents, some signed and some with multiple versions. Passwords are written only to the
`--passwords-out` file.

## Documentation

- [docs/architecture.md](docs/architecture.md)
- [docs/security-model.md](docs/security-model.md)
- [docs/test-plan.md](docs/test-plan.md)
- [docs/operations.md](docs/operations.md)
