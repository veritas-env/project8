"""Synthetic demo data for DocuTrust: two organisations with staff and a set of
documents (some signed, some with multiple versions). Every name is invented.
Used by `python -m app.cli seed-demo`."""

from __future__ import annotations

import hashlib
import random
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .core.security import hash_password
from .models import Activity, Document, DocumentVersion, Membership, User, Workspace

DOMAIN = "docutrust.lab"
ORGS = [
    ("Meridian Legal", "Contract and policy management for Meridian Legal.",
     [("priya.raman", "Priya Raman", "Partner", "owner"), ("scanner-a", "Alex Morgan", "Paralegal", "member"),
      ("marcus.webb", "Marcus Webb", "Contracts Manager", "manager"), ("elena.kovacs", "Elena Kovacs", "Paralegal", "member"),
      ("owen.price", "Owen Price", "Auditor", "viewer")],
     [("Master Services Agreement — Brightline", "contract"), ("NDA — Corran Logistics", "agreement"),
      ("Data Processing Addendum", "policy"), ("Employment Contract Template", "contract"),
      ("Supplier Code of Conduct", "policy"), ("Q3 Compliance Report", "report"), ("Invoice 2026-0412", "invoice"),
      ("Lease Agreement — Unit 4", "agreement"), ("Privacy Policy v3", "policy"), ("Settlement Agreement — redacted", "agreement")]),
    ("Northgate Finance", "Finance document control.",
     [("scanner-b", "Jordan Blake", "Finance Director", "owner"), ("amara.osei", "Amara Osei", "Controller", "manager"),
      ("lucas.ferreira", "Lucas Ferreira", "Accountant", "member")],
     [("Annual Accounts 2025", "report"), ("Audit Engagement Letter", "contract"), ("Expense Policy", "policy"),
      ("Invoice 2026-5590", "invoice"), ("Board Minutes — October", "report"), ("Bank Facility Agreement", "agreement")]),
]


def seed_demo(s: Session, upload_dir, seed: int = 2026) -> dict[str, str]:
    if s.scalar(select(Workspace.id).limit(1)) is not None:
        raise RuntimeError("database already has organisations; reset it first")
    rnd = random.Random(seed)
    now = datetime.now(timezone.utc)
    storage = Path(upload_dir)
    storage.mkdir(parents=True, exist_ok=True)
    passwords: dict[str, str] = {}

    def user(local, name, title, admin=False):
        pw = "Lab-" + secrets.token_urlsafe(18)
        u = User(email=f"{local}@{DOMAIN}", display_name=name, job_title=title, password_hash=hash_password(pw), is_platform_admin=admin)
        s.add(u)
        s.flush()
        passwords[u.email] = pw
        return u

    user("platform-admin", "Platform Administrator", "IT Security", admin=True)
    for name, desc, people, docs in ORGS:
        ws = Workspace(name=name, description=desc)
        s.add(ws)
        s.flush()
        staff, managers = [], []
        for local, pname, title, role in people:
            u = user(local, pname, title)
            s.add(Membership(workspace_id=ws.id, user_id=u.id, role=role))
            if role != "viewer":
                staff.append(u)
            if role in ("owner", "manager"):
                managers.append(u)

        for title, category in docs:
            author = rnd.choice(staff)
            created = now - timedelta(days=rnd.randint(5, 120))
            doc = Document(workspace_id=ws.id, title=title, category=category, created_by=author.id, created_at=created)
            s.add(doc)
            s.flush()
            n_versions = rnd.choice([1, 1, 2, 3])
            last_v = None
            for vno in range(1, n_versions + 1):
                body = f"{title}\nVersion {vno}\n{'=' * 40}\n{rnd.choice(['Confidential.', 'For internal use.', 'Draft for review.'])}\n".encode()
                vid = __import__("uuid").uuid4()
                (storage / vid.hex).write_bytes(body)
                v = DocumentVersion(id=vid, workspace_id=ws.id, document_id=doc.id, version_no=vno,
                                    filename=f"{title[:30].replace(' ', '_')}-v{vno}.txt", content_type="text/plain",
                                    size=len(body), sha256=hashlib.sha256(body).hexdigest(), uploaded_by=author.id,
                                    created_at=created + timedelta(days=vno))
                s.add(v)
                s.flush()
                last_v = v
            doc.current_version_id = last_v.id
            if rnd.random() < 0.6:  # most documents are signed off
                signer = rnd.choice(managers)
                doc.signed_sha256 = last_v.sha256
                doc.signed_by = signer.id
                doc.signed_at = created + timedelta(days=n_versions + 1)
            s.add(Activity(workspace_id=ws.id, actor_id=author.id, verb="created", object_type="document", object_id=doc.id,
                           summary=f"created “{title}”", at=created))
    s.commit()
    return passwords
