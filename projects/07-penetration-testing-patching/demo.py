"""End-to-end demo for Project 07.

Scenario:
  1. Start the vulnerable staging app.
  2. Red-Team exploits SQLi, SSRF, auth bypass.
  3. Blue-Team patches all three vulnerabilities.
  4. Red-Team re-attacks; exploits should fail.
  5. Vulnerability analysis reports all patched.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import ExecutionLog  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from staging_app import init_db  # noqa: E402
from agents import (  # noqa: E402
    StagingAppManager,
    RedTeamAgent,
    BlueTeamAgent,
    VulnAnalysisAgent,
)


def main() -> None:
    data_dir = Path(__file__).resolve().parent / ".demo-state"
    data_dir.mkdir(parents=True, exist_ok=True)
    log = ExecutionLog(data_dir / "exec.jsonl")

    # Phase 0: Set up a temp copy of the staging app so the original stays vulnerable
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        staging_src = Path(__file__).resolve().parent / "staging_app.py"
        app_copy = tmp_path / "staging_app.py"
        shutil.copy(staging_src, app_copy)

        init_db()  # initialize the real DB

        # Phase 1: Start the vulnerable staging app (test client on the copy)
        print("[demo] Phase 1: Red-Team attacking...")
        manager = StagingAppManager(app_copy, use_test_client=True)
        manager.start()
        time.sleep(0.5)

        red = RedTeamAgent(manager, log)
        blue = BlueTeamAgent(app_copy, log)
        vuln = VulnAnalysisAgent(log)

        try:
            # Red-team exploits
            red_results = red.run()
            print(json.dumps(red_results, indent=2))
            assert red_results["sql_injection"].get("success") is True, "SQLi exploit failed"
            assert red_results["auth_bypass"].get("success") is True, "Auth bypass exploit failed"

            # Phase 2: Blue-Team patches the temp copy
            print("[demo] Phase 2: Blue-Team patching...")
            blue_results = blue.run()
            print(json.dumps(blue_results, indent=2))
            assert all(r.get("patched") for r in blue_results.values()), "not all patches applied"

            # Phase 3: Reload app with patches; re-attack
            print("[demo] Phase 3: Reloading app with patches...")
            manager.stop()
            manager.start()
            time.sleep(0.5)

            # Phase 4: Re-attempt exploits (should fail)
            print("[demo] Phase 4: Re-attempting exploits...")
            red_results2 = red.run()
            print(json.dumps(red_results2, indent=2))
            assert not any(r.get("success") for r in red_results2.values()), "exploit still works after patch"

            # Phase 5: Vulnerability analysis
            print("[demo] Phase 5: Vulnerability analysis...")
            vuln_report = vuln.run(red_results, blue_results)
            print(json.dumps(vuln_report, indent=2))
            assert vuln_report["all_patched"], "not all vulnerabilities patched"

            print("[demo] PASS — all exploits succeeded, patches applied, exploits blocked after patch")

        finally:
            manager.stop()


if __name__ == "__main__":
    main()