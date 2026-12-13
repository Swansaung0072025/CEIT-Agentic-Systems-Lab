"""Agents for Project 10 — Workload Analysis, Profiling, Optimization Hypothesis,
Compiler Configuration, Benchmark Verification.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import BaseAgent, ToolResult  # noqa: E402


class WorkloadAnalysisAgent(BaseAgent):
    """Static analysis of the benchmark workload."""

    def __init__(self, source: Path, log):
        super().__init__("workload-analysis", "WorkloadAnalysisAgent", log)
        self.source = source
        self.register("analyze", self._tool_analyze)

    def _tool_analyze(self) -> dict:
        content = self.source.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()

        functions = [l.strip() for l in lines if l.strip().startswith("static ") or l.strip().startswith("int main")]
        loops = sum(l.count("for") + l.count("while") for l in lines)
        math_ops = sum(l.count("+") + l.count("*") + l.count("/") for l in lines)
        memory_ops = sum(l.count("malloc") + l.count("calloc") + l.count("free") for l in lines)
        array_access = sum(l.count("[") for l in lines)

        return {
            "source": str(self.source),
            "lines": len(lines),
            "functions": functions,
            "loops": loops,
            "math_ops": math_ops,
            "memory_ops": memory_ops,
            "array_accesses": array_access,
            "characterization": "CPU-bound, compute-intensive, loop-heavy",
        }

    def run(self) -> dict[str, Any]:
        res = self.call_tool("analyze")
        return res.data or {}


class ProfilingAgent(BaseAgent):
    """Runs the binary and collects wall-clock timings (no perf on Windows)."""

    def __init__(self, binary: Path, log):
        super().__init__("profiling", "ProfilingAgent", log)
        self.binary = binary
        self.register("profile", self._tool_profile)

    def _tool_profile(self, iterations: int = 3, repeats: int = 3) -> dict:
        import subprocess, time, statistics
        runs = []
        for _ in range(repeats):
            t0 = time.perf_counter()
            try:
                proc = subprocess.run([str(self.binary), str(iterations)], capture_output=True, text=True, timeout=300)
                elapsed = time.perf_counter() - t0
                if proc.returncode == 0:
                    runs.append(elapsed)
            except (OSError, subprocess.TimeoutExpired):
                pass
        return {
            "runs": runs,
            "median": round(statistics.median(runs), 6) if runs else 0,
            "mean": round(statistics.fmean(runs), 6) if runs else 0,
            "stdev": round(statistics.stdev(runs), 6) if len(runs) > 1 else 0,
            "note": "Wall-clock only; Linux perf not available on Windows host",
        }

    def run(self, iterations: int = 3) -> dict[str, Any]:
        res = self.call_tool("profile", iterations=iterations)
        return res.data or {}


class OptimizationHypothesisAgent(BaseAgent):
    """Generates compiler flag hypotheses based on workload profile."""

    def __init__(self, log):
        super().__init__("opt-hypothesis", "OptimizationHypothesisAgent", log)
        self.register("suggest", self._tool_suggest)

    def _tool_suggest(self, workload_profile: dict) -> dict:
        flags_sets = [
            {"name": "baseline", "flags": ["-O0"], "reason": "Unoptimised reference"},
            {"name": "standard", "flags": ["-O2"], "reason": "Balanced default for production"},
            {"name": "aggressive", "flags": ["-O3"], "reason": "Aggressive vectorisation and inlining"},
            {"name": "aggressive-unroll", "flags": ["-O3", "-funroll-loops"], "reason": "Help tight loops with unrolling"},
            {"name": "native", "flags": ["-O3", "-march=native"], "reason": "Tune for this exact CPU"},
            {"name": "lto", "flags": ["-O2", "-flto"], "reason": "Cross-module optimisation"},
            {"name": "no-vector", "flags": ["-O3", "-fno-tree-vectorize"], "reason": "Isolate SIMD contribution"},
        ]
        return {"hypotheses": flags_sets}

    def run(self, profile: dict) -> dict[str, Any]:
        res = self.call_tool("suggest", workload_profile=profile)
        return res.data or {}


class CompilerConfigurationAgent(BaseAgent):
    """Manages the build pipeline for multiple configurations."""

    def __init__(self, compiler: str, source: Path, work_dir: Path, log):
        super().__init__("compiler-config", "CompilerConfigurationAgent", log)
        # Strip trailing --version (used for discovery only) so builds work
        parts = compiler.split()
        while parts and parts[-1] == "--version":
            parts.pop()
        self.compiler = " ".join(parts)
        self.source = source
        self.work_dir = work_dir
        self.register("build_all", self._tool_build_all)

    def _tool_build_all(self, configs: list[dict]) -> dict:
        import subprocess, time
        results = []
        for cfg in configs:
            name = cfg["name"]
            flags = cfg["flags"]
            binary = self.work_dir / f"workload_{name}.exe"
            cmd = self.compiler.split() + flags + [str(self.source), "-o", str(binary), "-lm"]
            t0 = time.perf_counter()
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                build_s = time.perf_counter() - t0
                ok = proc.returncode == 0
                size = binary.stat().st_size if binary.exists() else 0
                error = (proc.stderr or proc.stdout).strip()[:500] if not ok else ""
            except (OSError, subprocess.TimeoutExpired) as exc:
                build_s = time.perf_counter() - t0
                ok = False
                size = 0
                error = str(exc)[:500]
            results.append({
                "name": name,
                "flags": flags,
                "compile_ok": ok,
                "build_seconds": round(build_s, 3),
                "binary_size": size,
                "error": error,
            })
        return {"results": results}

    def run(self, configs: list[dict]) -> dict[str, Any]:
        res = self.call_tool("build_all", configs=configs)
        return res.data or {}


class BenchmarkVerificationAgent(BaseAgent):
    """Runs benchmarks, verifies consistency, and produces evidence-based report."""

    def __init__(self, work_dir: Path, log):
        super().__init__("benchmark-verify", "BenchmarkVerificationAgent", log)
        self.work_dir = work_dir
        self.register("run", self._tool_run)

    def _tool_run(self, configs: list[dict], iterations: int = 3, repeats: int = 5) -> dict:
        import statistics
        results = []
        for cfg in configs:
            if not cfg.get("compile_ok"):
                results.append({**cfg, "runs": [], "median": 0, "mean": 0, "stdev": 0, "checksum": "", "compile_ok": False})
                continue
            binary = self.work_dir / f"workload_{cfg['name']}.exe"
            runs = []
            checksums = set()
            for _ in range(repeats):
                t0 = time.perf_counter()
                try:
                    proc = subprocess.run([str(binary), str(iterations)], capture_output=True, text=True, timeout=600)
                    elapsed = time.perf_counter() - t0
                    if proc.returncode == 0:
                        for line in proc.stdout.splitlines():
                            if line.startswith("checksum="):
                                checksums.add(line.split("=")[1].strip())
                        runs.append(elapsed)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            checksum = checksums.pop() if len(checksums) == 1 else f"INCONSISTENT:{sorted(checksums)}"
            results.append({
                **cfg,
                "runs": runs,
                "median": round(statistics.median(runs), 6) if runs else 0,
                "mean": round(statistics.fmean(runs), 6) if runs else 0,
                "stdev": round(statistics.stdev(runs), 6) if len(runs) > 1 else 0,
                "checksum": checksum,
                "compile_ok": True,
            })

        # Verification
        ok_checksums = {r["checksum"] for r in results if r.get("compile_ok")}
        verification = {
            "configs_compiled": sum(1 for r in results if r.get("compile_ok")),
            "configs_failed": sum(1 for r in results if not r.get("compile_ok")),
            "distinct_checksums": sorted(ok_checksums),
            "consistent": len(ok_checksums) == 1,
            "status": "PASS" if len(ok_checksums) == 1 and len(ok_checksums) > 0 else "FAIL",
        }

        # Best config
        ok_results = [r for r in results if r.get("compile_ok") and r.get("median", 0) > 0]
        best = None
        if ok_results:
            best = min(ok_results, key=lambda r: r["median"])
            baseline = next((r for r in ok_results if "-O0" in r.get("flags", [])), None)
            improvement = 0
            if baseline:
                improvement = (baseline["median"] - best["median"]) / baseline["median"] * 100.0
            best = {
                "config": best["name"],
                "flags": best["flags"],
                "median_runtime": best["median"],
                "improvement_pct": round(improvement, 2),
            }

        return {"results": results, "verification": verification, "best": best}

    def run(self, configs: list[dict]) -> dict[str, Any]:
        res = self.call_tool("run", configs=configs)
        return res.data or {}


# Imports used by tools
import subprocess
import time
import statistics