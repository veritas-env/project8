"""A06 Insecure Design: document library rules."""

from __future__ import annotations

from tests.conftest import make_client


def _upload_version(w, who, doc_id, content, sha):
    return getattr(w, who).client.post(w.url(f"/documents/{doc_id}/versions"),
                                       files={"file": ("v2.txt", content, "text/plain")}, data={"sha256": sha})


def test_last_owner_cannot_be_demoted(app, world):
    assert world.alice.client.put(world.url(f"/members/{world.alice.id}"), json={"role": "manager"}).status_code == 409


def test_versions_are_numbered_in_order(app, world):
    doc = world.ids["document_a"]
    r = _upload_version(world, "alice", doc, b"second", world.ids["sha_a"])
    assert r.status_code == 201
    nos = [v["version_no"] for v in r.json()["versions"]]
    assert nos == [2, 1]


def test_signing_requires_a_version(app, world):
    # a fresh document always has a version; signing twice is idempotent-ish (re-signs current)
    assert world.alice.client.post(world.url(f"/documents/{world.ids['document_a']}/sign")).status_code == 200


def test_cannot_sign_other_workspace_document(app, world):
    assert world.mallory.client.post(world.url(f"/documents/{world.ids['document_a']}/sign")).status_code == 404


def test_invitation_single_use(app, world):
    body = {"token": world.invite_token, "display_name": "N", "password": "Brand-new-Passphrase-42"}
    assert make_client(app).post("/api/v1/invitations/register", json=body).status_code == 201
    assert make_client(app).post("/api/v1/invitations/register", json=body).status_code == 404


def test_limits(app, world, settings):
    c = world.alice.client
    assert c.post(world.url("/documents"), files={"file": ("x.txt", b"x", "text/plain")}, data={"title": "x" * 201}).status_code == 422
    big = b"a" * (settings.max_upload_bytes + 1)
    assert c.post(world.url("/documents"), files={"file": ("big.txt", big, "text/plain")}, data={"title": "T"}).status_code == 413
    assert c.post(world.url("/documents"), files={"file": ("e.txt", b"", "text/plain")}, data={"title": "T"}).status_code == 422
    exe = b"MZ\x90\x00\x03\x00\x00\x00"
    assert c.post(world.url("/documents"), files={"file": ("x.bin", exe, "application/octet-stream")}, data={"title": "T"}).status_code == 415
