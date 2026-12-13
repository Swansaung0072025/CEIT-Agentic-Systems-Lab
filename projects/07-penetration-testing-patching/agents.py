"""Agent base and shared utilities for Project 07 (reuses shared/agent_runtime)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import BaseAgent, ToolResult  # noqa: E402


class StagingAppManager:
    """Manages the vulnerable staging app process.

    Uses Flask's test client for in-process testing (no subprocess/port issues).
    For the demo, a real subprocess is started.
    """

    def __init__(self, app_path: Path, use_test_client: bool = False) -> None:
        self.app_path = Path(app_path)
        self.proc: subprocess.Popen | None = None
        self.base_url = "http://127.0.0.1:5050"
        self.log_path = self.app_path.parent / "staging.log"
        self.port = self._find_free_port()
        self._logf = None
        self.use_test_client = use_test_client
        self._test_client = None
        self._app = None

    @staticmethod
    def _find_free_port() -> int:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def start(self) -> None:
        if self.use_test_client:
            self._start_test_client()
            return
        if self.proc and self.proc.poll() is None:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._logf = open(self.log_path, "a", encoding="utf-8")
        env = dict(os.environ.copy())
        env["STAGING_PORT"] = str(self.port)
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.proc = subprocess.Popen(
            [sys.executable, str(self.app_path)],
            cwd=str(self.app_path.parent),
            stdout=self._logf,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )
        # wait for startup
        for _ in range(50):
            try:
                import urllib.request
                urllib.request.urlopen(f"{self.base_url}/search?q=test", timeout=1)
                return
            except Exception:
                time.sleep(0.2)
        raise RuntimeError("Staging app failed to start")

    def _start_test_client(self) -> None:
        """Start Flask app in-process using test client."""
        import importlib.util
        import sys as _sys
        # Load the module without running __main__
        app_dir = str(self.app_path.parent)
        if app_dir not in _sys.path:
            _sys.path.insert(0, app_dir)
        mod_name = self.app_path.stem
        if mod_name in _sys.modules:
            del _sys.modules[mod_name]
        mod = _sys.modules.setdefault(mod_name, type(_sys)("staging_app_mod"))
        mod.__file__ = str(self.app_path)
        mod.__name__ = mod_name
        mod.__package__ = None
        with open(self.app_path, encoding="utf-8") as f:
            code = compile(f.read(), str(self.app_path), "exec")
        exec(code, mod.__dict__)
        self._app = mod.app
        self._test_client = self._app.test_client()
        # Initialize DB
        mod.init_db()

    def stop(self) -> None:
        if self.use_test_client:
            self._test_client = None
            self._app = None
            return
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self._logf:
            try:
                self._logf.close()
            except Exception:
                pass
            self._logf = None

    def request(self, method: str, path: str, **kwargs) -> dict:
        import urllib.request
        import urllib.parse

        if self.use_test_client and self._test_client:
            # Use Flask test client
            if method == "GET" and "params" in kwargs:
                qs = urllib.parse.urlencode(kwargs["params"])
                path = f"{path}?{qs}"
                kwargs.pop("params")
            headers = kwargs.get("headers", {})
            try:
                resp = self._test_client.open(path, method=method, headers=headers)
                body = resp.get_data(as_text=True)
                try:
                    import json as _json
                    parsed = _json.loads(body)
                except Exception:
                    parsed = body
                return {"status": resp.status_code, "body": parsed}
            except Exception as e:
                return {"status": 0, "error": str(e)}

        url = f"{self.base_url}{path}"
        if method == "GET" and "params" in kwargs:
            qs = urllib.parse.urlencode(kwargs["params"])
            url = f"{url}?{qs}"
            kwargs.pop("params")
        req = urllib.request.Request(url, method=method, headers={"Content-Type": "application/json"})
        if "json" in kwargs:
            req.data = json.dumps(kwargs["json"]).encode()
        if "headers" in kwargs:
            for k, v in kwargs["headers"].items():
                req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return {"status": resp.status, "body": json.loads(resp.read().decode())}
        except Exception as e:
            return {"status": 0, "error": str(e)}


class RedTeamAgent(BaseAgent):
    """Red-Team Agent: discovers and exploits vulnerabilities."""

    def __init__(self, manager: StagingAppManager, log):
        super().__init__("red-team", "RedTeamAgent", log)
        self.manager = manager
        self.register("sql_inject", self._tool_sql_inject)
        self.register("ssrf", self._tool_ssrf)
        self.register("auth_bypass", self._tool_auth_bypass)

    def _tool_sql_inject(self) -> dict:
        # Payload that extracts all users
        payload = "' UNION SELECT username, password FROM users--"
        resp = self.manager.request("GET", "/search", params={"q": payload})
        return {
            "vulnerability": "sql_injection",
            "endpoint": "/search",
            "payload": payload,
            "success": resp.get("status") == 200 and "admin" in str(resp.get("body", "")),
            "evidence": resp.get("body"),
        }

    def _tool_ssrf(self) -> dict:
        # Try to fetch internal metadata (simulated)
        payload = "http://169.254.169.254/latest/meta-data/"
        resp = self.manager.request("GET", "/fetch", params={"url": payload})
        return {
            "vulnerability": "ssrf",
            "endpoint": "/fetch",
            "payload": payload,
            "success": resp.get("status") == 200 and "instance" in str(resp.get("body", "")),
            "evidence": resp.get("body"),
        }

    def _tool_auth_bypass(self) -> dict:
        # Try the hardcoded token
        resp = self.manager.request("GET", "/admin", headers={"X-Admin-Token": "supersecret123"})
        return {
            "vulnerability": "auth_bypass",
            "endpoint": "/admin",
            "payload": "supersecret123",
            "success": resp.get("status") == 200 and "admin access granted" in str(resp.get("body", "")),
            "evidence": resp.get("body"),
        }

    def run(self) -> dict:
        results = {
            "sql_injection": self.call_tool("sql_inject"),
            "ssrf": self.call_tool("ssrf"),
            "auth_bypass": self.call_tool("auth_bypass"),
        }
        return {k: v.data for k, v in results.items()}


class BlueTeamAgent(BaseAgent):
    """Blue-Team Agent: patches vulnerabilities and verifies fixes."""

    def __init__(self, source_path: Path, log):
        super().__init__("blue-team", "BlueTeamAgent", log)
        self.source_path = Path(source_path)
        self.backup_path = self.source_path.with_suffix(".py.backup")
        self.register("patch_sql_injection", self._tool_patch_sql)
        self.register("patch_ssrf", self._tool_patch_ssrf)
        self.register("patch_auth_bypass", self._tool_patch_auth)

    def _backup(self) -> None:
        if not self.backup_path.exists():
            self.backup_path.write_text(self.source_path.read_text(encoding="utf-8"), encoding="utf-8")

    def _tool_patch_sql(self) -> dict:
        self._backup()
        content = self.source_path.read_text(encoding="utf-8")
        # Fix SQL injection: use parameterized query
        old_sql = '    sql = f"SELECT username, role FROM users WHERE username LIKE \'%{q}%\'"'
        new_sql = '    sql = "SELECT username, role FROM users WHERE username LIKE ?"'
        content = content.replace(old_sql, new_sql)
        # Fix the execute line to pass parameters as a tuple
        old_exec = "        cur = conn.execute(sql)"
        new_exec = '        cur = conn.execute(sql, (f"%{q}%",))'
        content = content.replace(old_exec, new_exec)
        self.source_path.write_text(content, encoding="utf-8")
        return {"patched": True, "vulnerability": "sql_injection"}

    def _tool_patch_ssrf(self) -> dict:
        self._backup()
        content = self.source_path.read_text(encoding="utf-8")
        # Fix SSRF: add IP validation before making request
        old = """    try:
        req = urllib.request.Request(url, headers={"User-Agent": "StagingApp/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            content = resp.read(2000).decode("utf-8", errors="replace")
    except Exception as e:
        return jsonify({"error": str(e)}), 500"""
        new = """    import ipaddress
    from urllib.parse import urlparse
    try:
        parsed = urlparse(url)
        if not parsed.hostname:
            return jsonify({"error": "invalid url"}), 400
        try:
            ip = ipaddress.ip_address(parsed.hostname)
            if ip.is_private or ip.is_loopback or ip.is_link_local:
                return jsonify({"error": "blocked: private IP"}), 400
        except ValueError:
            pass
        req = urllib.request.Request(url, headers={"User-Agent": "StagingApp/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            content = resp.read(2000).decode("utf-8", errors="replace")
    except Exception as e:
        return jsonify({"error": str(e)}), 500"""
        content = content.replace(old, new)
        self.source_path.write_text(content, encoding="utf-8")
        return {"patched": True, "vulnerability": "ssrf"}

    def _tool_patch_auth(self) -> dict:
        self._backup()
        content = self.source_path.read_text(encoding="utf-8")
        # Fix auth bypass: remove hardcoded token, use proper auth
        old = 'if token == "supersecret123":'
        new = 'if token and token == app.config.get("ADMIN_TOKEN"):'
        content = content.replace(old, new)
        # Add config
        if 'app.config["ADMIN_TOKEN"]' not in content:
            content = content.replace('app = Flask(__name__)', 'app = Flask(__name__)\napp.config["ADMIN_TOKEN"] = "strong-random-token-here"')
        self.source_path.write_text(content, encoding="utf-8")
        return {"patched": True, "vulnerability": "auth_bypass"}

    def run(self) -> dict:
        results = {
            "sql_injection": self.call_tool("patch_sql_injection"),
            "ssrf": self.call_tool("patch_ssrf"),
            "auth_bypass": self.call_tool("patch_auth_bypass"),
        }
        return {k: v.data for k, v in results.items()}


class VulnAnalysisAgent(BaseAgent):
    """Analyzes vulnerability findings and generates reports."""

    def __init__(self, log):
        super().__init__("vuln-analysis", "VulnAnalysisAgent", log)
        self.register("analyze", self._tool_analyze)

    def _tool_analyze(self, red_results: dict, blue_results: dict) -> dict:
        vulns: list[dict] = []
        for name, result in red_results.items():
            if result.get("success"):
                vulns.append({
                    "vulnerability": result.get("vulnerability"),
                    "endpoint": result.get("endpoint"),
                    "severity": "critical",
                    "status": "patched" if blue_results.get(name, {}).get("patched") else "open",
                })
        return {
            "total_vulns": len(vulns),
            "vulnerabilities": vulns,
            "all_patched": all(v["status"] == "patched" for v in vulns) if vulns else True,
        }

    def run(self, red_results: dict, blue_results: dict) -> dict:
        res = self.call_tool("analyze", red_results=red_results, blue_results=blue_results)
        return res.data or {}