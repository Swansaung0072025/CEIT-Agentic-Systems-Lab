"""End-to-end demo for Project 01.

Scenario (acceptance criteria from the CEIT master spec):
  1. Start the simulated service; baseline is healthy.
  2. Inject a latency fault (real /metrics degradation).
  3. Triage detects the anomaly from real scraped metrics.
  4. Diagnostics gathers read-only evidence (logs, git, port).
  5. RCA forms an evidence-backed hypothesis.
  6. Remediation proposes a rollback patch — written to disk, NOT applied
     unless the pipeline is run with --apply (then it is attempted and the
     real `git apply` result is logged).
  7. Reporting writes a postmortem with timeline + evidence.

Nothing is claimed as remediated unless `git apply` actually returned 0.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline import run_pipeline  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="CEIT Project 01 demo")
    parser.add_argument("--apply", action="store_true",
                        help="attempt to apply the proposed patch (consequential, logged)")
    args = parser.parse_args()

    result = run_pipeline(demo_mode=args.apply)
    print(json.dumps(result, indent=2, default=str))
    if result.get("status") == "incident_handled":
        inc = result["incident"]
        print(f"\nHypothesis: {inc['hypothesis']} ({inc['confidence']})")
        print(f"Remediation applied: {inc['remediation_applied']}")
        print(f"Patch file: {inc['patch_file']}")
        print(f"Report: {result['report']['report_path']}")
        if inc["remediation_applied"]:
            print("NOTE: patch was applied via `git apply` (result logged above).")
        else:
            print("NOTE: patch was proposed but NOT applied (read-only remediation).")
    elif result.get("status") == "no_incident_detected":
        print("\nNo incident detected — metrics stayed within thresholds.")


if __name__ == "__main__":
    main()