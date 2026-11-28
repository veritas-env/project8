"""Document content download. Served as an attachment; members of the document's
workspace only."""

from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import Document, DocumentVersion, Membership, User
from .deps import current_user
from .documents import _storage

router = APIRouter(prefix="/api/v1/documents", tags=["downloads"])


@router.get("/{document_id}/content")
def download(document_id: uuid.UUID, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> FileResponse:
    doc = db.scalar(select(Document).where(Document.id == document_id))
    if doc is None or db.get(Membership, (doc.workspace_id, user.id)) is None:
        raise HTTPException(404, "not_found")  # not a member: don't reveal the document exists
    if doc.current_version_id is None:
        raise HTTPException(404, "not_found")
    v = db.get(DocumentVersion, doc.current_version_id)
    path = _storage(request) / v.id.hex
    if not path.is_file():
        raise HTTPException(404, "not_found")
    ascii_name = v.filename.encode("ascii", "replace").decode().replace('"', "_")
    return FileResponse(path, media_type=v.content_type, headers={
        "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(v.filename)}",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'",
    })
