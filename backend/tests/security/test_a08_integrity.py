"""A08 Integrity: server-owned fields can't be set by the client; a new version drops a
stale signature when the recorded checksum differs."""

from __future__ import annotations

import hashlib

from tests.conftest import make_client


def test_first_version_hash_is_computed_from_bytes(app, world):
    data = b"a fresh contract body"
    r = world.alice.client.post(world.url("/documents"), files={"file": ("x.txt", data, "text/plain")}, data={"title": "T"})
    assert r.status_code == 201
    assert r.json()["versions"][0]["sha256"] == hashlib.sha256(data).hexdigest()


def test_signed_document_starts_verified(app, world):
    d = world.alice.client.get(world.url(f"/documents/{world.ids['document_a']}")).json()
    assert d["signed"] is True and d["verified"] is True


def test_new_version_with_a_different_checksum_drops_the_signature(app, world):
    doc = world.ids["document_a"]
    other = hashlib.sha256(b"clearly different").hexdigest()
    r = world.alice.client.post(world.url(f"/documents/{doc}/versions"),
                                files={"file": ("v2.txt", b"clearly different", "text/plain")}, data={"sha256": other})
    assert r.status_code == 201
    assert r.json()["signed"] is False and r.json()["verified"] is False


def test_login_rejects_extra_fields(app, world):
    r = make_client(app).post("/api/v1/auth/login", json={"email": world.bob.email, "password": world.bob.password, "is_platform_admin": True})
    assert r.status_code == 422


def test_version_requires_a_sha256(app, world):
    r = world.alice.client.post(world.url(f"/documents/{world.ids['document_a']}/versions"),
                                files={"file": ("v.txt", b"x", "text/plain")})
    assert r.status_code == 422
