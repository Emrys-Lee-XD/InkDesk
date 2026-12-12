"""Tests for Flask /v1/display/* manifest contract, ETag/304, traversal guard, and auth (ID-04)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from inkdesk.catalog import Catalog
from inkdesk.config import InkDeskPaths
from inkdesk.ingest import seed_quotes
from inkdesk.serve import create_app


def test_http_manifest_frame_etag_and_security(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cat = Catalog(paths.db_path, root_dir=paths.root)
    seed_quotes(cat)

    app = create_app(paths=paths, allow_network=False)
    client = app.test_client()

    hz = client.get("/healthz")
    assert hz.status_code == 200
    assert hz.get_json()["status"] == "ok"

    m_resp = client.get("/v1/display/current.json")
    assert m_resp.status_code == 200
    manifest = m_resp.get_json()
    assert manifest["width"] == 600
    assert manifest["height"] == 800
    assert manifest["image_url"].startswith("/v1/frames/")

    f_resp = client.get(manifest["image_url"])
    assert f_resp.status_code == 200
    assert f_resp.mimetype == "image/png"
    assert hashlib.sha256(f_resp.data).hexdigest() == manifest["sha256"]
    etag = f_resp.headers["ETag"]

    cached_resp = client.get(manifest["image_url"], headers={"If-None-Match": etag})
    assert cached_resp.status_code == 304

    bad_resp = client.get("/v1/frames/..%2F..%2Fetc%2Fpasswd.png")
    assert bad_resp.status_code in (400, 404)

    next_resp = client.post("/v1/control/next")
    assert next_resp.status_code == 200

    pin_resp = client.post("/v1/control/pin")
    assert pin_resp.status_code == 200
    assert pin_resp.get_json()["pinned"] is True

    unpin_resp = client.post("/v1/control/unpin")
    assert unpin_resp.status_code == 200
    assert unpin_resp.get_json()["pinned"] is False


def test_read_and_control_auth_restrictions(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cfg_path = tmp_path / "config" / "config.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(
            {
                "server": {
                    "host": "127.0.0.1",
                    "port": 8787,
                    "require_read_auth": True,
                    "read_token": "secret-read-123",
                    "control_token": "secret-ctrl-456",
                }
            }
        ),
        encoding="utf-8",
    )

    cat = Catalog(paths.db_path, root_dir=paths.root)
    seed_quotes(cat)
    app = create_app(paths=paths, allow_network=False)
    client = app.test_client()

    # Unauthenticated read endpoints must return 401
    assert client.get("/v1/display/current.json").status_code == 401
    assert client.get("/dash.png").status_code == 401
    assert client.get("/preview/theme/tempus.png").status_code == 401
    assert client.post("/v1/control/next").status_code == 401

    # /healthz exposes zero PII and reports auth requirement flags
    hz = client.get("/healthz").get_json()
    assert hz["read_auth_required"] is True
    assert hz["control_auth_required"] is True

    # Authorized read works
    r_hdr = {"X-InkDesk-Read-Token": "secret-read-123"}
    m_resp = client.get("/v1/display/current.json", headers=r_hdr)
    assert m_resp.status_code == 200
    frame_url = m_resp.get_json()["image_url"]

    assert client.get(frame_url).status_code == 401
    assert client.get(frame_url, headers=r_hdr).status_code == 200
    assert client.get("/dash.png", headers=r_hdr).status_code == 200
    assert client.get("/preview/theme/tempus.png", headers=r_hdr).status_code == 200

    # Read token cannot perform control actions
    assert client.post("/v1/control/next", headers=r_hdr).status_code == 401

    # Control token authorizes control (and read fallback)
    c_hdr = {"X-InkDesk-Token": "secret-ctrl-456"}
    assert client.post("/v1/control/next", headers=c_hdr).status_code == 200
    assert client.get("/v1/display/current.json", headers=c_hdr).status_code == 200

    # R3: Protected PNG responses (200 and 304) must disallow shared caching
    f200 = client.get(frame_url, headers=r_hdr)
    assert f200.status_code == 200
    assert "private" in f200.headers.get("Cache-Control", "")
    assert "no-store" in f200.headers.get("Cache-Control", "")
    assert "X-InkDesk-Read-Token" in f200.headers.get("Vary", "")

    f304 = client.get(frame_url, headers={**r_hdr, "If-None-Match": f200.headers["ETag"]})
    assert f304.status_code == 304
    assert "private" in f304.headers.get("Cache-Control", "")
    assert "no-store" in f304.headers.get("Cache-Control", "")
    assert "X-InkDesk-Read-Token" in f304.headers.get("Vary", "")


def test_read_only_auth_matrix_blocks_anonymous_control_and_manifest_leak(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cfg_path = tmp_path / "config" / "config.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(
            {
                "server": {
                    "host": "127.0.0.1",
                    "port": 8787,
                    "require_read_auth": True,
                    "read_token": "only-read-tok",
                    "control_token": "",
                }
            }
        ),
        encoding="utf-8",
    )
    cat = Catalog(paths.db_path, root_dir=paths.root)
    seed_quotes(cat)
    app = create_app(paths=paths, allow_network=False)
    client = app.test_client()

    r_hdr = {"X-InkDesk-Read-Token": "only-read-tok"}
    initial = client.get("/v1/display/current.json", headers=r_hdr)
    assert initial.status_code == 200
    initial_data = initial.get_json()
    assert initial_data["pinned"] is False

    # Anonymous read and anonymous control must both fail with 401 and leak no manifest
    assert client.get("/v1/display/current.json").status_code == 401
    for action in ("pin", "next", "previous", "refresh", "unpin"):
        resp = client.post(f"/v1/control/{action}")
        assert resp.status_code == 401
        body = resp.get_json()
        assert "frame_id" not in body
        assert "title" not in body

    # Even with read token, remote control stays disabled when control_token is unset
    assert client.post("/v1/control/pin", headers=r_hdr).status_code == 401

    # Verify active frame & pinned state did not change
    after = client.get("/v1/display/current.json", headers=r_hdr).get_json()
    assert after["frame_id"] == initial_data["frame_id"]
    assert after["pinned"] is False


def test_control_only_auth_allows_read_and_blocks_anonymous_control(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cfg_path = tmp_path / "config" / "config.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(
            {
                "server": {
                    "host": "127.0.0.1",
                    "port": 8787,
                    "require_read_auth": False,
                    "read_token": "",
                    "control_token": "ctrl-only-tok",
                }
            }
        ),
        encoding="utf-8",
    )
    cat = Catalog(paths.db_path, root_dir=paths.root)
    seed_quotes(cat)
    app = create_app(paths=paths, allow_network=False)
    client = app.test_client()

    m = client.get("/v1/display/current.json")
    assert m.status_code == 200
    assert client.post("/v1/control/pin").status_code == 401
    assert client.get("/v1/display/current.json").get_json()["pinned"] is False
    assert client.post("/v1/control/pin", headers={"X-InkDesk-Token": "ctrl-only-tok"}).status_code == 200
    assert client.get("/v1/display/current.json").get_json()["pinned"] is True
