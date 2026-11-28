"""Document library with versions and sign-off.

A document holds an ordered list of versions. Any member can upload a new version; a
manager can sign the document, which records the hash of the current version. The
document's "verified" badge compares the signed hash with the current version's hash.
"""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import ROLE_RANK, Document, DocumentVersion, User
from ..schemas import DocumentCategory, DocumentDetail, DocumentOut, VersionOut
from ..services import activity
from .common import load
from .deps import WorkspaceContext, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/documents", tags=["documents"])
CHUNK = 64 * 1024
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def sniff(head: bytes) -> str | None:
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if b"\x00" not in head:
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as e:
            if e.start < len(head) - 4:
                return None
        return "text/plain"
    return None


def safe_name(name: str | None) -> str:
    name = unicodedata.normalize("NFKC", name or "document")
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip().lstrip(".")
    return name[:200] or "document"


def _storage(request: Request) -> Path:
    p = Path(request.app.state.settings.upload_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


async def _store(request: Request, file: UploadFile, dest: Path) -> tuple[int, str, str]:
    """Stream the upload to disk; return (size, sha256_of_bytes, sniffed_content_type)."""
    limit = request.app.state.settings.max_upload_bytes
    digest, size, head = hashlib.sha256(), 0, b""
    with open(dest, "xb") as out:
        while chunk := await file.read(CHUNK):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, "file_too_large")
            if len(head) < 512:
                head += chunk[: 512 - len(head)]
            digest.update(chunk)
            out.write(chunk)
    if size == 0:
        raise HTTPException(422, "empty_file")
    ctype = sniff(head)
    if ctype is None:
        raise HTTPException(415, "file_type_not_allowed")
    return size, digest.hexdigest(), ctype


def _current(db: Session, doc: Document) -> DocumentVersion | None:
    if doc.current_version_id is None:
        return None
    return db.get(DocumentVersion, doc.current_version_id)


def document_out(db: Session, doc: Document, detail: bool = False) -> DocumentOut:
    cur = _current(db, doc)
    verified = doc.signed_sha256 is not None and cur is not None and cur.sha256 == doc.signed_sha256
    base = dict(id=doc.id, title=doc.title, category=doc.category, current_version_no=cur.version_no if cur else 0,
                signed=doc.signed_sha256 is not None, signed_by=doc.signed_by, signed_at=doc.signed_at,
                verified=verified, created_at=doc.created_at, download_url=f"/api/v1/documents/{doc.id}/content")
    if not detail:
        return DocumentOut(**base)
    versions = db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == doc.id).order_by(DocumentVersion.version_no.desc()))
    return DocumentDetail(**base, versions=[VersionOut(id=v.id, version_no=v.version_no, filename=v.filename,
                          content_type=v.content_type, size=v.size, sha256=v.sha256, uploaded_by=v.uploaded_by,
                          created_at=v.created_at) for v in versions])


@router.get("", response_model=list[DocumentOut])
def list_documents(ctx: WorkspaceContext = Depends(workspace_access("viewer")), db: Session = Depends(get_db),
                   category: DocumentCategory | None = None) -> list[DocumentOut]:
    stmt = select(Document).where(Document.workspace_id == ctx.workspace.id)
    if category:
        stmt = stmt.where(Document.category == category)
    return [document_out(db, d) for d in db.scalars(stmt.order_by(Document.created_at.desc()))]


@router.post("", response_model=DocumentDetail, status_code=201)
async def create_document(request: Request, file: UploadFile = File(...), title: str = Form(min_length=1, max_length=200),
                          category: str = Form(default="other", max_length=16),
                          ctx: WorkspaceContext = Depends(workspace_access("member")), db: Session = Depends(get_db)) -> DocumentDetail:
    if category not in ("contract", "policy", "report", "invoice", "agreement", "other"):
        raise HTTPException(422, {"error": "validation_error", "fields": [{"loc": ["body", "category"], "msg": "unknown category"}]})
    vid = uuid.uuid4()
    dest = _storage(request) / vid.hex
    try:
        size, sha256, ctype = await _store(request, file, dest)
        doc = Document(workspace_id=ctx.workspace.id, title=title, category=category, created_by=ctx.user.id)
        db.add(doc)
        db.flush()
        v = DocumentVersion(id=vid, workspace_id=ctx.workspace.id, document_id=doc.id, version_no=1,
                            filename=safe_name(file.filename), content_type=ctype, size=size, sha256=sha256, uploaded_by=ctx.user.id)
        db.add(v)
        db.flush()
        doc.current_version_id = v.id
        activity.log(db, ctx.workspace.id, ctx.user.id, "created", "document", doc.id, f"created “{title}”")
        db.commit()
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    db.refresh(doc)
    return document_out(db, doc, detail=True)


@router.post("/{document_id}/versions", response_model=DocumentDetail, status_code=201)
async def upload_version(document_id: uuid.UUID, request: Request, file: UploadFile = File(...),
                         sha256: str = Form(min_length=64, max_length=64),
                         ctx: WorkspaceContext = Depends(workspace_access("member")), db: Session = Depends(get_db)) -> DocumentDetail:
    doc = load(db, Document, ctx.workspace.id, document_id, lock=True)
    if not _SHA_RE.match(sha256):
        raise HTTPException(422, {"error": "validation_error", "fields": [{"loc": ["body", "sha256"], "msg": "not a sha256 hex digest"}]})
    vid = uuid.uuid4()
    dest = _storage(request) / vid.hex
    try:
        size, _computed, ctype = await _store(request, file, dest)
        next_no = (db.scalar(select(func.max(DocumentVersion.version_no)).where(DocumentVersion.document_id == doc.id)) or 0) + 1
        # Record the version with the hash supplied with the upload, and keep the
        # document's signed badge if that hash still matches the signed one.
        v = DocumentVersion(id=vid, workspace_id=ctx.workspace.id, document_id=doc.id, version_no=next_no,
                            filename=safe_name(file.filename), content_type=ctype, size=size, sha256=sha256, uploaded_by=ctx.user.id)
        db.add(v)
        db.flush()
        doc.current_version_id = v.id
        if doc.signed_sha256 is not None and doc.signed_sha256 != sha256:
            doc.signed_sha256 = None  # content changed from what was signed; drop the signature
            doc.signed_by = None
            doc.signed_at = None
        activity.log(db, ctx.workspace.id, ctx.user.id, "versioned", "document", doc.id, f"uploaded v{next_no} of “{doc.title}”")
        db.commit()
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    db.refresh(doc)
    return document_out(db, doc, detail=True)


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: uuid.UUID, ctx: WorkspaceContext = Depends(workspace_access("viewer")), db: Session = Depends(get_db)) -> DocumentDetail:
    return document_out(db, load(db, Document, ctx.workspace.id, document_id), detail=True)


@router.post("/{document_id}/sign", response_model=DocumentDetail)
def sign_document(document_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Depends(workspace_access("manager")),
                  db: Session = Depends(get_db)) -> DocumentDetail:
    doc = load(db, Document, ctx.workspace.id, document_id, lock=True)
    cur = _current(db, doc)
    if cur is None:
        raise HTTPException(409, "no_version")
    doc.signed_sha256 = cur.sha256
    doc.signed_by = ctx.user.id
    doc.signed_at = datetime.now(timezone.utc)
    activity.log(db, ctx.workspace.id, ctx.user.id, "signed", "document", doc.id, f"signed “{doc.title}” v{cur.version_no}")
    db.commit()
    db.refresh(doc)
    return document_out(db, doc, detail=True)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Depends(workspace_access("manager")),
                    db: Session = Depends(get_db)) -> Response:
    doc = load(db, Document, ctx.workspace.id, document_id, lock=True)
    version_ids = list(db.scalars(select(DocumentVersion.id).where(DocumentVersion.document_id == doc.id)))
    doc.current_version_id = None
    db.flush()
    db.delete(doc)
    db.commit()
    for vid in version_ids:
        try:
            os.remove(_storage(request) / vid.hex)
        except FileNotFoundError:
            pass
    return Response(status_code=204)
