"""Tests for Flask /v1/display/* manifest contract, ETag/304, traversal guard, and control."""

from __future__ import annotations

import hashlib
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

    # Path traversal / invalid frame_id must be rejected
    bad_resp = client.get("/v1/frames/..%2F..%2Fetc%2Fpasswd.png")
    assert bad_resp.status_code in (400, 404)

    # Control actions: next, pin, unpin
    next_resp = client.post("/v1/control/next")
    assert next_resp.status_code == 200

    pin_resp = client.post("/v1/control/pin")
    assert pin_resp.status_code == 200
    assert pin_resp.get_json()["pinned"] is True

    unpin_resp = client.post("/v1/control/unpin")
    assert unpin_resp.status_code == 200
    assert unpin_resp.get_json()["pinned"] is False
