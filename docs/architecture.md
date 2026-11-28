# Architecture

- **Frontend**: Next.js. Pages: organisations, document library (with sign/verify badges
  and category filter), document detail (versions, sign-off, upload new version, download),
  team & invitations, invitation landing page. The new-version form computes the file's
  SHA-256 in the browser and sends it with the upload.
- **Backend**: FastAPI. Routers: `auth`, `workspaces` (members), `invitations`, `documents`
  (documents, versions, sign), `downloads` (content), `admin` (security events, alerts).
- **Data model**: `workspaces` (organisations) → `memberships(role)`, `invitations`,
  `documents` (with `current_version_id`, `signed_sha256`, `signed_by`) → `document_versions`;
  `activity`; `security_events` (append-only) and `alerts`. Files are stored by version UUID.
- **Sign-off**: a manager signs a document, recording the current version's hash; the
  "verified" badge compares the signed hash with the current version's recorded checksum.
- **Demo data**: `python -m app.cli seed-demo` (see `app/demo_data.py`).
