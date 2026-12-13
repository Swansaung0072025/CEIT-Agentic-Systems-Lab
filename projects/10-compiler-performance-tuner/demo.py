"""End-to-end demo for Project 10.

Scenario (acceptance criteria):
  1. Compile and benchmark a real workload using multiple configurations.
  2. Compare measured results.
  3. Produce an evidence-based optimization report.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import ExecutionLog  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tuner import (  # noqa: E402
    CompilerDiscovery,
    FlagAnalyzer,
    PerformanceTuner,
    hardware_profile,
    generate_report,
)
from agents import (  # noqa: E402
    WorkloadAnalysisAgent,
    ProfilingAgent,
    OptimizationHypothesisAgent,
    CompilerConfigurationAgent,
    BenchmarkVerificationAgent,
)


def main() -> None:
    data_dir = Path(__file__).resolve().parent / ".demo-state"
    data_dir.mkdir(parents=True, exist_ok=True)
    log = ExecutionLog(data_dir / "exec.jsonl")

    print("[demo] Project 10: Autonomous Compiler Flag & Performance Tuner")

    # 1. Compiler Discovery
    print("[demo] Phase 1: Compiler Discovery")
    cd = CompilerDiscovery()
    disc = cd.discover()
    print(json.dumps(disc, indent=2))
    assert disc["compiler"], "no compiler found"
    print(f"[demo] Using: {disc['compiler']} ({disc['version']})")

    # 2. Workload Analysis
    print("[demo] Phase 2: Workload Analysis")
    source = Path(__file__).resolve().parent / "workloads" / "benchmark_workload.c"
    wa = WorkloadAnalysisAgent(source, log)
    analysis = wa.run()
    print(json.dumps(analysis, indent=2))
    assert analysis.get("characterization") == "CPU-bound, compute-intensive, loop-heavy"

    # 3. Flag Analysis (static)
    print("[demo] Phase 3: Flag Trade-off Analysis")
    fa = FlagAnalyzer()
    analyzer_results = []
    for flags in [
        ["-O0"], ["-O2"], ["-O3"], ["-O3", "-funroll-loops"],
        ["-O3", "-march=native"], ["-O2", "-flto"], ["-O3", "-fno-tree-vectorize"],
    ]:
        analyzer_results.append({"config": "+".join(flags), "flags": flags, "analysis": fa.analyze(flags)})
        print(f"  {' '.join(flags)}: {analyzer_results[-1]['analysis']['risks'] or 'no risks'}")

    # 4. Build & Benchmark via Tuner
    print("[demo] Phase 4: Build & Benchmark")
    work_dir = data_dir / "build"
    tuner = PerformanceTuner(disc["compiler"], source, work_dir)
    results = tuner.run_all(iterations=3, repeats=5)
    print(f"[demo] Compiled {sum(r.compile_ok for r in results)}/{len(results)} configs")

    # 5. Verification
    print("[demo] Phase 5: Correctness Verification")
    verification = tuner.verify_results(results)
    print(json.dumps(verification, indent=2))
    assert verification["status"] == "PASS", "Checksums inconsistent across configs"

    # 6. Best Selection
    print("[demo] Phase 6: Best Configuration Selection")
    best = tuner.select_best(results)
    print(json.dumps(best, indent=2))

    # 7. Full Report
    print("[demo] Phase 7: Evidence-Based Report")
    hw = hardware_profile()
    report = generate_report(results, verification, best, analyzer_results, hw)
    report_path = data_dir / "optimization_report.md"
    report_path.write_text(report, encoding="utf-8")
    print(f"[demo] Report written to {report_path}")

    # Also test the agent pipeline
    print("[demo] Phase 8: Agent Pipeline Test")
    # Workload Analysis Agent
    wa2 = WorkloadAnalysisAgent(source, log)
    wa2.run()
    # Profiling Agent (after best binary built)
    if best.get("best"):
        best_binary = work_dir / f"workload_{best['best']}.exe"
        pa = ProfilingAgent(best_binary, log)
        pa.run()
    # Optimization Hypothesis Agent
    oha = OptimizationHypothesisAgent(log)
    oha.run({"characterization": "CPU-bound"})
    # Compiler Configuration Agent
    cca = CompilerConfigurationAgent(disc["compiler"], source, work_dir, log)
    cca.run([
        {"name": "baseline", "flags": ["-O0"]},
        {"name": "standard", "flags": ["-O2"]},
    ])
    # Benchmark Verification Agent
    bva = BenchmarkVerificationAgent(work_dir, log)
    bva.run([])

    print("\n[demo] PASS — compiler discovery, workload analysis, flag analysis, build, benchmark, verification, report")

if __name__ == "__main__":
    main()