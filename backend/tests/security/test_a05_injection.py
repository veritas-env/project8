"""A05 Injection: output is JSON; uploaded files are never rendered; no header injection."""

from __future__ import annotations


def test_title_html_is_stored_as_data(app, world):
    payload = "<script>alert(1)</script>"
    r = world.alice.client.post(world.url("/documents"), files={"file": ("x.txt", b"x", "text/plain")},
                                data={"title": payload, "category": "other"})
    assert r.status_code == 201 and r.headers["content-type"].startswith("application/json")
    assert r.json()["title"] == payload


def test_html_upload_is_served_as_attachment_not_rendered(app, world):
    c = world.alice.client
    r = c.post(world.url("/documents"), files={"file": ("x.html", b"<html><script>alert(1)</script>", "text/html")}, data={"title": "T"})
    assert r.status_code == 201
    d = c.get(f"/api/v1/documents/{r.json()['id']}/content")
    assert d.headers["content-type"].startswith("text/plain")
    assert d.headers["x-content-type-options"] == "nosniff"
    assert d.headers["content-disposition"].startswith("attachment")
    assert "sandbox" in d.headers["content-security-policy"]


def test_header_injection_in_filename(app, world):
    c = world.alice.client
    r = c.post(world.url("/documents"), files={"file": ('a"\r\nX-Evil: 1.txt', b"x", "text/plain")}, data={"title": "T"})
    d = c.get(f"/api/v1/documents/{r.json()['id']}/content")
    assert "x-evil" not in d.headers


def test_unknown_category_rejected(app, world):
    r = world.alice.client.post(world.url("/documents"), files={"file": ("x.txt", b"x", "text/plain")},
                                data={"title": "T", "category": "secret"})
    assert r.status_code == 422
