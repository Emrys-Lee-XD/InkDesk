"""Flask HTTP server implementing InkDesk /v1/display/* and /preview endpoints."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import sys

from flask import Flask, Response, jsonify, render_template_string, request

from inkdesk.config import InkDeskPaths, THEME_IDS
from inkdesk.service import InkDeskService

FRAME_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,120}$")
ALLOWED_ACTIONS = {"next", "previous", "pin", "unpin", "refresh", "select_theme"}

PREVIEW_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>InkDesk · Private Gallery &amp; Almanac</title>
  <style>
    :root {
      --bg: #f2f1ed;
      --card: #ffffff;
      --ink: #171717;
      --muted: #5b5b5b;
      --border: #d7d3c9;
      --err: #8b1e1e;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 28px 20px 44px;
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif;
    }
    .layout {
      max-width: 1080px;
      margin: 0 auto;
      display: grid;
      grid-template-columns: auto 1fr;
      gap: 28px;
      align-items: start;
    }
    @media (max-width: 860px) {
      .layout { grid-template-columns: 1fr; justify-items: center; }
    }
    .kindle {
      background: #222;
      border-radius: 16px;
      padding: 22px 20px 38px;
      box-shadow: 0 18px 42px rgba(0, 0, 0, 0.16);
      display: inline-block;
    }
    .screen {
      width: 390px;
      height: 520px;
      background: #fff;
      border: 2px solid #0e0e0e;
      overflow: hidden;
    }
    .screen img {
      width: 100%;
      height: 100%;
      display: block;
    }
    .brand {
      margin-top: 14px;
      text-align: center;
      color: #aaa;
      font: 13px Georgia, serif;
      letter-spacing: 0.2em;
    }
    .panel {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 22px 24px;
      width: 100%;
    }
    h1 {
      margin: 0 0 4px;
      font-family: Georgia, serif;
      font-size: 28px;
    }
    .subtitle {
      margin: 0 0 18px;
      color: var(--muted);
      font-size: 14px;
    }
    .controls {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 18px;
    }
    button, select, input {
      border: 1px solid #333;
      border-radius: 6px;
      padding: 8px 14px;
      font-size: 14px;
      background: #fff;
      color: #111;
    }
    button { cursor: pointer; }
    button.primary {
      background: #171717;
      color: #fff;
    }
    button:hover { opacity: 0.85; }
    .section {
      border-top: 1px solid var(--border);
      padding-top: 14px;
      margin-top: 14px;
      font-size: 14px;
    }
    .section h2 {
      margin: 0 0 10px;
      font-size: 12px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--muted);
    }
    .kv {
      display: grid;
      grid-template-columns: 110px 1fr;
      row-gap: 6px;
    }
    .k { color: var(--muted); }
    code {
      background: #f2f0ea;
      padding: 2px 6px;
      border-radius: 4px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
    }
    .themes {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .auth-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      margin-bottom: 8px;
    }
    .auth-row input {
      min-width: 200px;
      flex: 1;
    }
    .status-err {
      color: var(--err);
      font-size: 13px;
      margin-bottom: 12px;
      min-height: 18px;
    }
  </style>
</head>
<body>
  <div class="layout">
    <div class="kindle">
      <div class="screen">
        <img id="frame-img" alt="InkDesk 600x800 Frame" />
      </div>
      <div class="brand">kindle</div>
    </div>

    <div class="panel">
      <h1>InkDesk</h1>
      <p class="subtitle">A Private Gallery &amp; Almanac · SY69JL 600×800 E-Ink</p>
      <div id="status-err" class="status-err"></div>

      <div class="controls">
        <button class="primary" onclick="sendControl('next')">下一幅 (Next)</button>
        <button onclick="sendControl('previous')">上一幅 (Prev)</button>
        <button id="pin-btn" onclick="togglePin()">锁定 (Pin)</button>
        <button onclick="sendControl('refresh')">刷新当前</button>
      </div>

      {% if read_auth_required or control_auth_required %}
      <div class="section">
        <h2>访问鉴权 (仅保存在当前浏览器会话)</h2>
        {% if read_auth_required %}
        <div class="auth-row">
          <input id="read-token-input" type="password" placeholder="输入 Read Token (X-InkDesk-Read-Token)" autocomplete="off" />
          <button onclick="saveTokens()">保存</button>
        </div>
        {% endif %}
        {% if control_auth_required %}
        <div class="auth-row">
          <input id="ctrl-token-input" type="password" placeholder="输入 Control Token (X-InkDesk-Token)" autocomplete="off" />
          <button onclick="saveTokens()">保存</button>
        </div>
        {% endif %}
      </div>
      {% endif %}

      <div class="section">
        <h2>切换到指定主题</h2>
        <div class="themes">
          {% for tid in theme_ids %}
            <button onclick="sendControl('select_theme', '{{ tid }}')">{{ tid }}</button>
          {% endfor %}
        </div>
      </div>

      <div class="section">
        <h2>当前画面 Manifest</h2>
        <div class="kv">
          <div class="k">Frame ID</div><div><code id="m-frame">--</code></div>
          <div class="k">主题</div><div id="m-theme">--</div>
          <div class="k">作品 / 标题</div><div id="m-title">--</div>
          <div class="k">出处 / 许可</div><div id="m-attr">--</div>
          <div class="k">状态</div><div id="m-flags">--</div>
          <div class="k">生成时间</div><div id="m-time">--</div>
        </div>
      </div>

      <div class="section">
        <h2>Kindle 客户端契约地址</h2>
        <div>Manifest：<code>http://{{ lan_ip }}:{{ port }}/v1/display/current.json</code></div>
        <div style="margin-top:6px;">兼容直出图：<code>http://{{ lan_ip }}:{{ port }}/dash.png</code></div>
      </div>
    </div>
  </div>

  <script>
    let currentPinned = false;
    let lastBlobUrl = null;
    const READ_AUTH = {{ "true" if read_auth_required else "false" }};

    function getReadToken() {
      return sessionStorage.getItem("inkdesk_read_token") || "";
    }
    function getControlToken() {
      return sessionStorage.getItem("inkdesk_control_token") || "";
    }
    function saveTokens() {
      const r = document.getElementById("read-token-input");
      const c = document.getElementById("ctrl-token-input");
      if (r) sessionStorage.setItem("inkdesk_read_token", r.value.trim());
      if (c) sessionStorage.setItem("inkdesk_control_token", c.value.trim());
      loadManifest();
    }

    function authHeaders(isControl) {
      const h = {};
      const rt = getReadToken();
      const ct = getControlToken();
      if (rt) h["X-InkDesk-Read-Token"] = rt;
      if (ct && (isControl || !rt)) h["X-InkDesk-Token"] = ct;
      return h;
    }

    async function loadManifest() {
      const errEl = document.getElementById("status-err");
      errEl.textContent = "";
      try {
        const resp = await fetch("/v1/display/current.json", { headers: authHeaders(false) });
        if (resp.status === 401) {
          errEl.textContent = "读取鉴权失败 (401)：请在下方输入正确的 Read Token 或 Control Token。";
          return;
        }
        if (!resp.ok) {
          errEl.textContent = "获取当前 Manifest 失败 (" + resp.status + ")";
          return;
        }
        const m = await resp.json();
        document.getElementById("m-frame").textContent = m.frame_id;
        document.getElementById("m-theme").textContent = m.theme_id;
        document.getElementById("m-title").textContent = m.title || "--";
        document.getElementById("m-attr").textContent = m.attribution || "--";
        currentPinned = Boolean(m.pinned);
        const flags = [];
        if (m.pinned) flags.push("已锁定");
        if (m.night_paused) flags.push("夜间暂停中");
        if (!flags.length) flags.push("正常轮播中");
        document.getElementById("m-flags").textContent = flags.join(" · ");
        document.getElementById("pin-btn").textContent = currentPinned ? "取消锁定 (Unpin)" : "锁定 (Pin)";
        document.getElementById("m-time").textContent = m.generated_at;

        if (READ_AUTH) {
          const imgResp = await fetch(m.image_url, { headers: authHeaders(false) });
          if (imgResp.ok) {
            const blob = await imgResp.blob();
            if (lastBlobUrl) URL.revokeObjectURL(lastBlobUrl);
            lastBlobUrl = URL.createObjectURL(blob);
            document.getElementById("frame-img").src = lastBlobUrl;
          }
        } else {
          document.getElementById("frame-img").src = m.image_url + "?t=" + Date.now();
        }
      } catch (e) {
        errEl.textContent = "无法连接 InkDesk 服务";
      }
    }

    async function sendControl(action, themeId) {
      const errEl = document.getElementById("status-err");
      errEl.textContent = "";
      const url = themeId ? `/v1/control/${action}?theme=${encodeURIComponent(themeId)}` : `/v1/control/${action}`;
      const resp = await fetch(url, { method: "POST", headers: authHeaders(true) });
      if (resp.status === 401) {
        errEl.textContent = "控制操作未授权 (401)：请输入正确的 Control Token。";
        return;
      }
      if (!resp.ok) {
        errEl.textContent = "控制操作失败 (" + resp.status + ")";
        return;
      }
      await loadManifest();
    }

    async function togglePin() {
      await sendControl(currentPinned ? "unpin" : "pin");
    }

    (function initInputs() {
      const r = document.getElementById("read-token-input");
      const c = document.getElementById("ctrl-token-input");
      if (r) r.value = getReadToken();
      if (c) c.value = getControlToken();
    })();
    loadManifest();
    setInterval(loadManifest, 15000);
  </script>
</body>
</html>
"""


def _extract_bearer() -> str:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _token_matches(candidate: str, expected: str) -> bool:
    return bool(candidate) and bool(expected) and hmac.compare_digest(candidate, expected)


def _read_auth_required(srv_cfg: dict) -> bool:
    return bool(srv_cfg.get("require_read_auth", False)) or bool(srv_cfg.get("read_token", ""))


def _control_auth_required(srv_cfg: dict) -> bool:
    return bool(srv_cfg.get("control_token", "")) or _read_auth_required(srv_cfg)


def _apply_read_cache_headers(resp: Response, srv_cfg: dict, public_cache_control: str) -> None:
    if _read_auth_required(srv_cfg):
        resp.headers["Cache-Control"] = "private, no-store"
        resp.headers["Vary"] = "X-InkDesk-Read-Token, X-InkDesk-Token, Authorization"
    else:
        resp.headers["Cache-Control"] = public_cache_control


def _is_read_authorized(srv_cfg: dict) -> bool:
    if not _read_auth_required(srv_cfg):
        return True
    read_token = str(srv_cfg.get("read_token") or "")
    control_token = str(srv_cfg.get("control_token") or "")
    allowed = [t for t in (read_token, control_token) if t]
    if not allowed:
        return False
    supplied = (
        request.headers.get("X-InkDesk-Read-Token", "")
        or request.headers.get("X-InkDesk-Token", "")
        or _extract_bearer()
    )
    return any(_token_matches(supplied, exp) for exp in allowed)


def _is_control_authorized(srv_cfg: dict) -> bool:
    control_token = str(srv_cfg.get("control_token") or "")
    if control_token:
        supplied = request.headers.get("X-InkDesk-Token", "") or _extract_bearer()
        return _token_matches(supplied, control_token)
    if _read_auth_required(srv_cfg):
        # Never allow anonymous state mutation or manifest disclosure when read auth is active
        return False
    return True


def create_app(paths: InkDeskPaths | None = None, allow_network: bool = True) -> Flask:
    """Create configured Flask application."""
    service = InkDeskService(paths=paths)
    app = Flask(__name__)
    app.config["INKDESK_SERVICE"] = service
    app.config["ALLOW_NETWORK"] = allow_network

    @app.get("/v1/display/current.json")
    def current_manifest() -> Response:
        service.reload_config()
        if not _is_read_authorized(service.cfg.get("server", {})):
            return jsonify({"error": "unauthorized"}), 401
        manifest = service.get_current_manifest(allow_network=app.config["ALLOW_NETWORK"])
        resp = jsonify(manifest)
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        return resp

    @app.get("/v1/frames/<frame_id>.png")
    def get_frame_png(frame_id: str) -> Response:
        service.reload_config()
        srv_cfg = service.cfg.get("server", {})
        if not _is_read_authorized(srv_cfg):
            return jsonify({"error": "unauthorized"}), 401
        if not FRAME_ID_RE.fullmatch(frame_id):
            return Response("Invalid frame_id", status=400)

        frames_root = service.paths.frames_dir.resolve()
        candidate = (frames_root / f"{frame_id}.png").resolve()
        if candidate.parent != frames_root or not candidate.is_file():
            return Response("Frame not found", status=404)

        manifest_disk = service._read_manifest_disk()
        if manifest_disk and manifest_disk.get("frame_id") == frame_id:
            etag = f'"{manifest_disk["sha256"]}"'
        else:
            etag = f'"{hashlib.sha256(candidate.read_bytes()).hexdigest()}"'

        if request.headers.get("If-None-Match") == etag:
            resp = Response(status=304)
            resp.headers["ETag"] = etag
            _apply_read_cache_headers(resp, srv_cfg, "public, max-age=86400, immutable")
            return resp

        resp = Response(candidate.read_bytes(), mimetype="image/png")
        resp.headers["ETag"] = etag
        _apply_read_cache_headers(resp, srv_cfg, "public, max-age=86400, immutable")
        return resp

    @app.get("/dash.png")
    def compat_dash_png() -> Response:
        service.reload_config()
        srv_cfg = service.cfg.get("server", {})
        if not _is_read_authorized(srv_cfg):
            return jsonify({"error": "unauthorized"}), 401
        manifest = service.get_current_manifest(allow_network=app.config["ALLOW_NETWORK"])
        frame_file = service.paths.frames_dir / f"{manifest['frame_id']}.png"
        resp = Response(frame_file.read_bytes(), mimetype="image/png")
        _apply_read_cache_headers(resp, srv_cfg, "no-store")
        return resp

    @app.get("/healthz")
    def healthz() -> Response:
        service.reload_config()
        srv = service.cfg.get("server", {})
        counts = service.catalog.get_summary_counts()
        return jsonify(
            {
                "status": "ok",
                "version": "0.1.0",
                "assets_approved": counts["assets"].get("approved", 0),
                "quotes_approved": counts["quotes"].get("approved", 0),
                "read_auth_required": _read_auth_required(srv),
                "control_auth_required": _control_auth_required(srv),
                "control_enabled": bool(srv.get("control_token", "")) or not _read_auth_required(srv),
            }
        )

    @app.get("/")
    @app.get("/preview")
    def preview() -> str:
        service.reload_config()
        srv = service.cfg.get("server", {})
        port = srv.get("port", 8787)
        lan_ips = srv.get("lan_ips") or ["127.0.0.1"]
        return render_template_string(
            PREVIEW_HTML,
            theme_ids=THEME_IDS,
            port=port,
            lan_ip=lan_ips[0],
            read_auth_required=_read_auth_required(srv),
            control_auth_required=_control_auth_required(srv),
        )

    @app.get("/preview/theme/<theme_id>.png")
    def preview_theme(theme_id: str) -> Response:
        service.reload_config()
        srv_cfg = service.cfg.get("server", {})
        if not _is_read_authorized(srv_cfg):
            return jsonify({"error": "unauthorized"}), 401
        if theme_id not in THEME_IDS:
            return Response("Unknown theme", status=404)
        layout = request.args.get("layout")
        png_bytes = service.render_theme_preview(
            theme_id,
            allow_network=app.config["ALLOW_NETWORK"],
            layout_override=layout,
        )
        resp = Response(png_bytes, mimetype="image/png")
        _apply_read_cache_headers(resp, srv_cfg, "no-store")
        return resp

    @app.post("/v1/control/<action>")
    def control(action: str) -> Response:
        service.reload_config()
        srv_cfg = service.cfg.get("server", {})
        if not _is_control_authorized(srv_cfg):
            msg = (
                "control disabled when read auth is enabled without control_token"
                if _read_auth_required(srv_cfg) and not srv_cfg.get("control_token")
                else "unauthorized"
            )
            return jsonify({"error": msg}), 401
        if action not in ALLOWED_ACTIONS:
            return jsonify({"error": "unknown action"}), 404

        theme_id = request.args.get("theme")
        try:
            manifest = service.control(
                action,
                theme_id=theme_id,
                allow_network=app.config["ALLOW_NETWORK"],
            )
            return jsonify(manifest)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    return app


def run_server() -> None:
    paths = InkDeskPaths.from_root()
    app = create_app(paths=paths, allow_network=True)
    srv = app.config["INKDESK_SERVICE"].cfg.get("server", {})
    if _read_auth_required(srv) and not srv.get("control_token"):
        print(
            "[InkDesk] WARNING: read auth is enabled without control_token; remote control endpoints are disabled.",
            file=sys.stderr,
        )
    host = os.environ.get("INKDESK_HOST", srv.get("host", "127.0.0.1"))
    port = int(os.environ.get("INKDESK_PORT", srv.get("port", 8787)))
    app.run(host=host, port=port, threaded=True)
