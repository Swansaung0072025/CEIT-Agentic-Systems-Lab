"""Tests for Project 10 — Autonomous Compiler Flag & Performance Tuner."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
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


def test_compiler_discovery() -> None:
    cd = CompilerDiscovery()
    disc = cd.discover()
    assert disc["compiler"], "Should find zig cc compiler"
    assert disc["kind"] in ("zig-cc", "zig-c++"), f"Expected zig cc, got {disc['kind']}"
    assert "clang" in disc["version"].lower()


def test_flag_analyzer() -> None:
    fa = FlagAnalyzer()
    # O0
    r = fa.analyze(["-O0"])
    assert r["max_optimization_level"] == 0
    # O3 with risks
    r = fa.analyze(["-O3", "-march=native"])
    assert r["max_optimization_level"] == 3
    assert any("portable" in risk for risk in r["risks"])
    # Ofast
    r = fa.analyze(["-Ofast"])
    assert any("IEEE" in risk for risk in r["risks"])
    # Unknown flags preserved
    r = fa.analyze(["-O2", "-Werror", "-fsanitize=address"])
    assert "-Werror" in r["unknown"]
    assert "-fsanitize=address" in r["unknown"]


def test_workload_analysis_agent() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        source = tmpdir / "test.c"
        source.write_text("""
#include <stdlib.h>
int main() {
    int *p = malloc(100);
    for (int i = 0; i < 100; i++) p[i] = i * i;
    free(p);
    return 0;
}
""")
        log = ExecutionLog(tmpdir / "exec.jsonl")
        wa = WorkloadAnalysisAgent(source, log)
        analysis = wa.run()
        assert analysis["lines"] > 0
        assert "malloc" in analysis.get("characterization", "") or analysis.get("loops", 0) > 0


def test_optimization_hypothesis_agent() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        log = ExecutionLog(Path(tmp) / "exec.jsonl")
        oha = OptimizationHypothesisAgent(log)
        hypotheses = oha.run({"characterization": "CPU-bound"})
        assert hypotheses["hypotheses"]
        names = {h["name"] for h in hypotheses["hypotheses"]}
        assert "baseline" in names
        assert "standard" in names
        assert "aggressive" in names
        assert "native" in names


def test_agents_pipeline() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        source = tmpdir / "test.c"
        source.write_text("int main() { return 0; }")
        work_dir = tmpdir / "build"
        work_dir.mkdir()

        log = ExecutionLog(tmpdir / "exec.jsonl")

        # Workload Analysis
        wa = WorkloadAnalysisAgent(source, log)
        wa.run()

        # Optimization Hypothesis
        oha = OptimizationHypothesisAgent(log)
        hypotheses = oha.run({"characterization": "CPU-bound"})
        assert hypotheses["hypotheses"]

        # Compiler Configuration
        cca = CompilerConfigurationAgent("python3 -m ziglang cc", source, work_dir, log)
        # Just test it doesn't crash
        result = cca.run([
            {"name": "test", "flags": ["-O0"]},
        ])
        assert "results" in result

        # Benchmark Verification
        bva = BenchmarkVerificationAgent(work_dir, log)
        bva.run([])


def test_hardware_profile() -> None:
    hw = hardware_profile()
    assert hw["platform"] in ("win32", "linux", "darwin")
    assert hw["logical_cpus"] is not None


def test_generate_report() -> None:
    # Create minimal mock data
    from dataclasses import dataclass
    from typing import Any

    @dataclass
    class MockResult:
        config: str
        flags: list[str]
        runs: list[float]
        median_runtime: float
        mean_runtime: float
        stdev_runtime: float
        min_runtime: float
        checksum: str
        build_seconds: float
        binary_size: int
        compile_ok: bool
        error: str = ""
        peak_memory_kb: int = 0

    results = [
        MockResult("baseline-O0", ["-O0"], [1.0, 1.1], 1.05, 1.05, 0.05, 1.0, "abc123", 0.5, 10000, True),
        MockResult("standard-O2", ["-O2"], [0.5, 0.45], 0.475, 0.475, 0.025, 0.45, "abc123", 0.8, 15000, True),
    ]
    verification = {"configs_compiled": 2, "configs_failed": 0, "distinct_checksums": ["abc123"], "consistent": True, "status": "PASS"}
    best = {"best": "standard-O2", "best_flags": ["-O2"], "best_median_runtime": 0.475, "best_binary_size": 15000, "baseline_config": "baseline-O0", "baseline_median_runtime": 1.05, "improvement_pct": 54.76}
    analyzer_results = [{"config": "standard-O2", "flags": ["-O2"], "analysis": {"risks": [], "notes": ["Balanced"]}}]
    hw = {"platform": "win32", "machine": "AMD64", "logical_cpus": 16}

    report = generate_report(results, verification, best, analyzer_results, hw)
    assert "Compiler Flag & Performance Tuning Report" in report
    assert "standard-O2" in report
    assert "Distinct result checksums: **1**" in report
    assert "All configurations agree: **True**" in report


if __name__ == "__main__":
    test_compiler_discovery()
    test_flag_analyzer()
    test_workload_analysis_agent()
    test_optimization_hypothesis_agent()
    test_agents_pipeline()
    test_hardware_profile()
    test_generate_report()
    print("All tests passed!")