"""Shared web foundation for CEIT Agentic Systems Laboratory.

Provides Flask blueprints, common templates, and a base app factory so every
project can expose a real web interface (API + dashboard) without duplicating
boilerplate. Lightweight — no database required, pure stdlib + Flask.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flask import Flask, Blueprint, render_template_string, jsonify, request


# ---------------------------------------------------------------------------
# Common Jinja2 template (inline, no template files needed)
# ---------------------------------------------------------------------------

BASE_HTML = """<!DOCTYPE html>
<html lang=\"en\">
<head>
<meta charset=\"UTF-8\">
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">
<title>{{ title }} — CEIT Lab</title>
<style>
  :root { --foreground: #0f172a; --muted-foreground: #64748b; --accent: #3b82f6; --border: #e2e8f0; --card: #ffffff; }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: var(--foreground); background: #f8fafc; line-height: 1.6; }
  .container { max-width: 960px; margin: 0 auto; padding: 2rem 1rem; }
  header { border-bottom: 1px solid var(--border); padding-bottom: 1rem; margin-bottom: 1.5rem; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 1rem; }
  h1 { font-size: 1.5rem; font-weight: 700; }
  h1 .accent { color: var(--accent); }
  .subtitle { color: var(--muted-foreground); font-size: 0.9rem; }
  .nav { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .nav a { text-decoration: none; color: var(--accent); font-size: 0.85rem; padding: 0.25rem 0.6rem; border: 1px solid var(--border); border-radius: 0.375rem; background: var(--card); }
  .nav a:hover { background: #eff6ff; }
  .status-bar { display: flex; gap: 0.5rem; margin-bottom: 1.5rem; flex-wrap: wrap; }
  .status-pill { padding: 0.2rem 0.6rem; border-radius: 999px; font-size: 0.75rem; font-weight: 600; border: 1px solid var(--border); }
  .status-pass { background: #dcfce7; color: #166534; border-color: #86efac; }
  .projects-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; }
  .project-card { background: var(--card); border: 1px solid var(--border); border-radius: 0.75rem; padding: 1rem; display: flex; flex-direction: column; }
  .project-card h3 { font-size: 0.95rem; margin-bottom: 0.4rem; }
  .project-id { font-size: 0.65rem; font-weight: 700; color: var(--accent); text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 0.4rem; }
  .project-card p { font-size: 0.8rem; color: var(--muted-foreground); margin-bottom: 0.6rem; flex: 1; }
  .tech-stack { display: flex; gap: 0.25rem; flex-wrap: wrap; margin-bottom: 0.6rem; }
  .tech-tag { font-size: 0.65rem; padding: 0.1rem 0.4rem; border: 1px solid var(--border); border-radius: 0.25rem; background: #f1f5f9; color: var(--muted-foreground); }
  .demo-link { margin-top: auto; display: inline-block; font-size: 0.75rem; color: var(--accent); text-decoration: none; font-weight: 600; border: 1px solid var(--accent); padding: 0.3rem 0.6rem; border-radius: 0.375rem; text-align: center; width: 100%; }
  .demo-link:hover { background: #eff6ff; }
  .api-section { background: var(--card); border: 1px solid var(--border); border-radius: 0.75rem; padding: 1rem; margin-bottom: 1.5rem; }
  .api-section h3 { font-size: 0.95rem; margin-bottom: 0.5rem; }
  .endpoint { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.75rem; background: #f1f5f9; padding: 0.2rem 0.4rem; border-radius: 0.25rem; margin-bottom: 0.3rem; display: block; color: #0f172a; }
  .method-get { color: #16a34a; } .method-post { color: #dc2626; }
  footer { margin-top: 2rem; padding-top: 1rem; border-top: 1px solid var(--border); color: var(--muted-foreground); font-size: 0.8rem; }
  .badge { display: inline-block; font-size: 0.7rem; padding: 0.1rem 0.4rem; border-radius: 0.25rem; background: #e2e8f0; color: var(--muted-foreground); margin-left: 0.4rem; }
</style>
</head>
<body>
<div class=\"container\">
  <header>
    <div>
      <h1>{{ title }} <span class=\"accent\">CEIT Lab</span></h1>
      <div class=\"subtitle\">{{ subtitle }}</div>
    </div>
    <div class=\"nav\">
      <a href=\"/\">Home</a>
      {% for name, url in nav_items %}
      <a href=\"{{ url }}\">{{ name }}</a>
      {% endfor %}
    </div>
  </header>

  <div class=\"status-bar\">
    <span class=\"status-pill status-pass\">● {{ project }} — PASS</span>
    <span class=\"status-pill\">● Tests: {{ tests_pass }}</span>
    <span class=\"status-pill\">● Web API: {{ web_status }}</span>
  </div>

  {% block content %}{% endblock %}

  <footer>
    CEIT Agentic Systems Laboratory — {{ project }} — independently runnable engineering project
  </footer>
</div>
</body>
</html>"""


def create_app(project_name: str, project_id: str, subtitle: str,
               nav_items: list[tuple[str, str]] | None = None,
               tests_pass: str = "—", web_status: str = "online") -> Flask:
    """Create a Flask app with a common base layout for a CEIT project.

    Does NOT register any routes — each project registers its own.
    """
    app = Flask(__name__)
    nav_items = nav_items or []

    @app.route("/health")
    def _health():
        return {"status": "ok", "project": project_id, "timestamp": utc_now()}

    return app


def register_api_blueprint(app: Flask, name: str, routes: dict[str, Any]) -> None:
    """Register a simple JSON API blueprint with GET/POST route handlers."""
    bp = Blueprint(name, __name__)

    for path, handlers in routes.items():
        methods = list(handlers.keys())

        @bp.route(path, methods=methods, endpoint=f"{name}_{path.replace('/', '_').replace('-', '_')}")
        def _handler(_handlers=handlers, _path=path):
            method = request.method.lower()
            handler = _handlers.get(method)
            if handler is None:
                return jsonify({"error": "method not allowed"}), 405
            try:
                data = handler()
                return jsonify(data)
            except Exception as exc:  # log, never conceal
                return jsonify({"error": str(exc)}), 500

    app.register_blueprint(bp, url_prefix="/api")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()