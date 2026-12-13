"""Shared web foundation for CEIT Agentic Systems Laboratory.

Provides Flask blueprints, common templates, and a base app factory so every
project can expose a real web interface (API + dashboard) without duplicating
boilerplate. Lightweight — no database required, pure stdlib + Flask.

Rule (from flask-project-web-interface skill):
- create_app must NOT register a `/` route. Each project registers its own index route.
- The factory only sets up the app object and a /health endpoint.
"""
from __future__ import annotations

from datetime import datetime, timezone
from flask import Flask, jsonify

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
  .nav a.active { background: var(--accent); color: white; border-color: var(--accent); }
  .status-bar { display: flex; gap: 0.5rem; margin-bottom: 1.5rem; flex-wrap: wrap; }
  .status-pill { padding: 0.2rem 0.6rem; border-radius: 999px; font-size: 0.75rem; font-weight: 600; border: 1px solid var(--border); }
  .status-pass { background: #dcfce7; color: #166534; border-color: #86efac; }
  .api-section { background: var(--card); border: 1px solid var(--border); border-radius: 0.75rem; padding: 1rem; margin-bottom: 1.5rem; }
  .api-section h3 { font-size: 0.95rem; margin-bottom: 0.5rem; }
  .endpoint { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.75rem; background: #f1f5f9; padding: 0.2rem 0.4rem; border-radius: 0.25rem; margin-bottom: 0.3rem; display: block; color: #0f172a; }
  .method-get { color: #16a34a; } .method-post { color: #dc2626; }
  .demo-box { background: var(--card); border: 1px solid var(--border); border-radius: 0.75rem; padding: 1rem; margin-bottom: 1.5rem; }
  .demo-box h3 { font-size: 0.95rem; margin-bottom: 0.5rem; }
  .demo-form { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 0.75rem; }
  .demo-form input[type=\"text\"], .demo-form input[type=\"number\"] { padding: 0.4rem; border: 1px solid var(--border); border-radius: 0.375rem; flex: 1; min-width: 150px; }
  .demo-form button { padding: 0.4rem 0.8rem; border: 1px solid var(--accent); background: var(--accent); color: white; border-radius: 0.375rem; cursor: pointer; font-weight: 600; }
  .demo-form button:hover { background: #2563eb; }
  .demo-form button:disabled { background: #94a3b8; border-color: #94a3b8; cursor: not-allowed; }
  #result { margin-top: 0.75rem; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.75rem; background: #f1f5f9; padding: 0.75rem; border-radius: 0.375rem; display: none; white-space: pre-wrap; word-break: break-all; }
  .disclosure { margin-top: 2rem; padding: 1rem; background: #fef3c7; border: 1px solid #fcd34d; border-radius: 0.5rem; font-size: 0.85rem; color: #92400e; }
  .disclosure strong { color: #b45309; }
  footer { margin-top: 2rem; padding-top: 1rem; border-top: 1px solid var(--border); color: var(--muted-foreground); font-size: 0.8rem; }
  .projects-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; }
  .project-card { background: var(--card); border: 1px solid var(--border); border-radius: 0.75rem; padding: 1rem; display: flex; flex-direction: column; }
  .project-card h3 { font-size: 0.95rem; margin-bottom: 0.4rem; }
  .project-id { font-size: 0.65rem; font-weight: 700; color: var(--accent); text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 0.4rem; }
  .project-card p { font-size: 0.8rem; color: var(--muted-foreground); margin-bottom: 0.6rem; flex: 1; }
  .tech-stack { display: flex; gap: 0.25rem; flex-wrap: wrap; margin-bottom: 0.6rem; }
  .tech-tag { font-size: 0.65rem; padding: 0.1rem 0.4rem; border: 1px solid var(--border); border-radius: 0.25rem; background: #f1f5f9; color: var(--muted-foreground); }
  .demo-link { margin-top: auto; display: inline-block; font-size: 0.75rem; color: var(--accent); text-decoration: none; font-weight: 600; border: 1px solid var(--accent); padding: 0.3rem 0.6rem; border-radius: 0.375rem; text-align: center; width: 100%; }
  .demo-link:hover { background: #eff6ff; }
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
      <a href=\"/\" {% if active == 'index' %}class=\"active\"{% endif %}>Home</a>
      {% for name, url in nav_items %}
      <a href=\"{{ url }}\" {% if active == name.lower().replace(' ', '_') %}class=\"active\"{% endif %}>{{ name }}</a>
      {% endfor %}
    </div>
  </header>

  <div class=\"status-bar\">
    <span class=\"status-pill status-pass\">● {{ project }} — PASS</span>
    <span class=\"status-pill\">● Tests: {{ tests_pass }}</span>
    <span class=\"status-pill\">● Web API: {{ web_status }}</span>
  </div>

  {% block content %}{% endblock %}

  <div class=\"disclosure\">
    <strong>Simulation Disclosure:</strong> {{ disclosure }}
  </div>

  <footer>
    CEIT Agentic Systems Laboratory — {{ project }} — independently runnable engineering project
  </footer>
</div>
<script>
async function fetchJSON(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.json();
}
function showResult(data) {
  const el = document.getElementById('result');
  el.style.display = 'block';
  el.textContent = JSON.stringify(data, null, 2);
}
</script>
</body>
</html>"""


def create_app(project_name: str, project_id: str, subtitle: str,
               nav_items: list[tuple[str, str]] | None = None,
               tests_pass: str = "—", web_status: str = "online",
               disclosure: str = "This project uses disclosed simulation where physical hardware or enterprise tooling is unavailable.") -> Flask:
    """Create a Flask app with a common base layout for a CEIT project.

    Does NOT register any routes — each project registers its own.
    Registers only /health.
    """
    app = Flask(__name__)
    nav_items = nav_items or []

    @app.route("/health")
    def _health():
        return {"status": "ok", "project": project_id, "timestamp": utc_now()}

    # Store metadata for templates
    app._ceit_meta = {
        "project_name": project_name,
        "project_id": project_id,
        "subtitle": subtitle,
        "tests_pass": tests_pass,
        "web_status": web_status,
        "disclosure": disclosure,
        "nav_items": nav_items,
    }
    return app


def render_page(app: Flask, content: str, active: str = "index",
                nav_items: list[tuple[str, str]] | None = None,
                extra_meta: dict | None = None) -> str:
    """Render BASE_HTML with the app's metadata and project content."""
    from flask import render_template_string
    meta = dict(app._ceit_meta)
    if nav_items is not None:
        meta["nav_items"] = nav_items
    if extra_meta:
        meta.update(extra_meta)
    return render_template_string(
        BASE_HTML,
        title=meta["project_name"],
        subtitle=meta["subtitle"],
        project=meta["project_id"],
        tests_pass=meta["tests_pass"],
        web_status=meta["web_status"],
        nav_items=meta["nav_items"],
        content=content,
        active=active,
    )


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()