"""A01 Broken Access Control: routes covered, workspaces isolated, roles hold, CSRF enforced."""

from __future__ import annotations

import re
import uuid

import pytest

from tests.conftest import make_client

PUBLIC = {("POST", "/api/v1/auth/login"), ("POST", "/api/v1/invitations/preview"), ("POST", "/api/v1/invitations/register")}
ADMIN_PREFIX = "/api/v1/admin/"
BODIES = {
    ("POST", "/api/v1/workspaces/{workspace_id}/documents"): "DOC",
    ("POST", "/api/v1/workspaces/{workspace_id}/documents/{document_id}/versions"): "VERSION",
    ("POST", "/api/v1/workspaces/{workspace_id}/documents/{document_id}/sign"): {},
    ("PUT", "/api/v1/workspaces/{workspace_id}/members/{user_id}"): {"json": {"role": "viewer"}},
    ("POST", "/api/v1/workspaces/{workspace_id}/invitations"): {"json": {"email": "x@lab.test", "role": "viewer"}},
    ("DELETE", "/api/v1/workspaces/{workspace_id}/invitations/{invitation_id}"): {},
    ("POST", "/api/v1/auth/password"): {"json": {"current_password": "x", "new_password": "y"}},
    ("POST", "/api/v1/invitations/accept"): {"json": {"token": "x" * 43}},
}
SHA = "a" * 64


def operations(app):
    ops = []
    for path, item in app.openapi()["paths"].items():
        for method in item:
            if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                ops.append((method.upper(), path))
    return sorted(ops)


def fill(path, w, ws="a", res="a"):
    values = {"workspace_id": w.ws_a if ws == "a" else w.ws_b, "document_id": w.ids[f"document_{res}"],
              "invitation_id": w.ids["invitation_a"], "user_id": w.bob.id, "alert_id": 1}

    def sub(m):
        if m.group(1) not in values:
            pytest.fail(f"no test value for {{{m.group(1)}}}")
        return str(values[m.group(1)])

    return re.sub(r"{(\w+)}", sub, path)


def call(client, method, path, template):
    body = BODIES.get((method, template), {})
    if body == "DOC":
        return client.request(method, path, files={"file": ("x.txt", b"x", "text/plain")}, data={"title": "T", "category": "other"})
    if body == "VERSION":
        return client.request(method, path, files={"file": ("x.txt", b"x", "text/plain")}, data={"sha256": SHA})
    return client.request(method, path, **body)


def test_route_table_is_known(app):
    assert len(operations(app)) >= 18


def test_every_non_public_route_requires_auth(app, world):
    anon = make_client(app)
    for method, path in operations(app):
        if (method, path) in PUBLIC:
            continue
        assert call(anon, method, fill(path, world), path).status_code == 401, f"{method} {path}"


def test_every_workspace_route_hides_other_workspaces(app, world):
    for method, path in operations(app):
        if "{workspace_id}" not in path:
            continue
        assert call(world.mallory.client, method, fill(path, world), path).status_code == 404, f"{method} {path}"


def test_document_content_is_member_only(app, world):
    # the flat download route must not leak another workspace's document
    assert world.mallory.client.get(f"/api/v1/documents/{world.ids['document_a']}/content").status_code == 404
    assert world.alice.client.get(f"/api/v1/documents/{world.ids['document_a']}/content").status_code == 200


def test_admin_routes_hidden(app, world):
    for method, path in operations(app):
        if not path.startswith(ADMIN_PREFIX):
            continue
        assert call(world.alice.client, method, fill(path, world), path).status_code == 404
    assert world.root.client.get("/api/v1/admin/alerts").status_code == 200


@pytest.mark.parametrize("who,method,suffix,status", [
    ("vera", "POST", "/documents", 403),            # viewers can't upload
    ("bob", "POST", "/documents/{d}/sign", 403),    # members can't sign
    ("bob", "DELETE", "/documents/{d}", 403),       # members can't delete
    ("adam", "POST", "/documents/{d}/sign", 200),   # managers sign
])
def test_role_matrix(app, world, who, method, suffix, status):
    url = world.url(suffix.format(d=world.ids["document_a"]))
    client = getattr(world, who).client
    if suffix == "/documents":
        r = client.request(method, url, files={"file": ("x.txt", b"x", "text/plain")}, data={"title": "T"})
    else:
        r = client.request(method, url)
    assert r.status_code == status, r.text


def test_csrf_required_on_writes(app, world):
    c = make_client(app)
    c.cookies = world.alice.client.cookies
    url = world.url(f"/documents/{world.ids['document_a']}/sign")
    assert c.post(url).status_code == 403
    assert c.post(url, headers={"X-CSRF-Token": world.alice.csrf}).status_code == 200


@pytest.mark.parametrize("ctype", ["application/x-www-form-urlencoded", "text/plain"])
def test_cross_site_form_refused(app, world, ctype):
    assert world.alice.client.post(world.url(f"/documents/{world.ids['document_a']}/sign"), content=b"x=1",
                                   headers={"Content-Type": ctype}).status_code == 415


def test_upload_filename_cannot_traverse(app, world, settings):
    import pathlib
    r = world.alice.client.post(world.url("/documents"), files={"file": ("../../etc/passwd", b"data", "text/plain")}, data={"title": "T"})
    assert r.status_code == 201
    assert all(re.fullmatch(r"[0-9a-f]{32}", p.name) for p in pathlib.Path(settings.upload_dir).iterdir())


def test_unknown_ids(app, world):
    assert world.alice.client.get(world.url(f"/documents/{uuid.uuid4()}")).status_code == 404
    assert world.alice.client.get(world.url("/documents/1%20OR%201=1")).status_code == 422
