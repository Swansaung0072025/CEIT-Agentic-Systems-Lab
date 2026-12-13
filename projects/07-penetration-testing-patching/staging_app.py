"""Vulnerable staging application for Project 07.

A minimal Flask app with intentional vulnerabilities:
- SQL Injection in /search endpoint (string interpolation)
- SSRF in /fetch endpoint (no IP validation)
- Auth bypass in /admin endpoint (hardcoded token)
"""
from __future__ import annotations

import sqlite3
import urllib.request
from flask import Flask, jsonify, request

app = Flask(__name__)


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect("staging.db")
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = sqlite3.connect("staging.db")
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user'
        )
        """
    )
    cur.execute("DELETE FROM users")
    cur.execute(
        "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
        ("admin", "admin123", "admin"),
    )
    cur.execute(
        "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
        ("alice", "password123", "user"),
    )
    conn.commit()
    conn.close()


@app.route("/search")
def search():
    """VULNERABLE: SQL injection via string interpolation."""
    q = request.args.get("q", "")
    if not q:
        return jsonify({"error": "missing query"}), 400
    conn = get_db()
    # VULNERABLE: direct string interpolation
    sql = f"SELECT username, role FROM users WHERE username LIKE '%{q}%'"
    try:
        cur = conn.execute(sql)
        rows = [dict(r) for r in cur.fetchall()]
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()
    return jsonify({"results": rows})


@app.route("/fetch")
def fetch():
    """VULNERABLE: SSRF via user-supplied URL (no IP validation)."""
    url = request.args.get("url", "")
    if not url:
        return jsonify({"error": "missing url"}), 400
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "StagingApp/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            content = resp.read(2000).decode("utf-8", errors="replace")
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    return jsonify({"content": content[:500]})


@app.route("/admin")
def admin():
    """VULNERABLE: Auth bypass via hardcoded token."""
    token = request.headers.get("X-Admin-Token", "")
    # VULNERABLE: hardcoded token bypass
    if token == "supersecret123":
        return jsonify({"message": "admin access granted", "role": "admin"})
    return jsonify({"error": "unauthorized"}), 401


if __name__ == "__main__":
    import os
    port = int(os.environ.get("STAGING_PORT", "5050"))
    init_db()
    app.run(host="127.0.0.1", port=port, debug=False)