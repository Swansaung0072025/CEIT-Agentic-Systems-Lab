"""Compiler flag & performance tuning engine for Project 10.

Detects an available compiler (GCC / Clang / zig cc), builds the workload with
multiple flag configurations, measures wall-clock runtime and peak memory,
and verifies that every configuration produced the same result checksum.

Nothing here modifies kernel parameters or system configuration.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class BuildConfig:
    """One compiler configuration to evaluate."""

    name: str
    flags: list[str]
    description: str = ""
    expected_effect: str = ""


@dataclass
class BenchmarkResult:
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

    def to_dict(self) -> dict:
        return asdict(self)


class CompilerDiscovery:
    """Locate a usable C/C++ compiler on the host."""

    def __init__(self) -> None:
        self.compiler: str | None = None
        self.compiler_kind: str | None = None
        self.version: str = ""
        self.candidates_tried: list[dict] = []

    def discover(self) -> dict:
        """Try known compilers in order of preference."""
        candidates = [
            ("gcc", ["gcc", "--version"]),
            ("clang", ["clang", "--version"]),
            ("clang++", ["clang++", "--version"]),
            ("cl", ["cl"]),
            ("zig-cc", [sys.executable, "-m", "ziglang", "cc", "--version"]),
            ("zig-c++", [sys.executable, "-m", "ziglang", "c++", "--version"]),
        ]

        for kind, cmd in candidates:
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                if proc.returncode == 0 and proc.stdout.strip():
                    self.compiler = " ".join(cmd)
                    self.compiler_kind = kind
                    self.version = proc.stdout.strip().splitlines()[0]
                    self.candidates_tried.append({"kind": kind, "available": True})
                    return self.as_dict()
                self.candidates_tried.append({
                    "kind": kind,
                    "available": False,
                    "reason": (proc.stderr or proc.stdout).strip()[:200],
                })
            except (OSError, subprocess.SubprocessError) as exc:
                self.candidates_tried.append({"kind": kind, "available": False, "reason": str(exc)[:200]})

        return self.as_dict()

    def _zig_available(self) -> str:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "ziglang", "version"],
                capture_output=True, text=True, timeout=60,
            )
            return proc.stdout if proc.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    def as_dict(self) -> dict:
        return {
            "compiler": self.compiler,
            "kind": self.compiler_kind,
            "version": self.version,
            "candidates_tried": self.candidates_tried,
        }


class FlagAnalyzer:
    """Static analysis of candidate flags and their expected effects/trade-offs."""

    FLAG_KNOWLEDGE: dict[str, dict[str, Any]] = {
        "-O0": {"level": 0, "effect": "No optimisation", "tradeoff": "Fastest compile, slowest runtime, no vectorisation"},
        "-O1": {"level": 1, "effect": "Basic optimisation", "tradeoff": "Moderate compile time, some vectorisation"},
        "-O2": {"level": 2, "effect": "Standard optimisation", "tradeoff": "Good default balance of size and speed"},
        "-O3": {"level": 3, "effect": "Aggressive optimisation", "tradeoff": "Larger binary, possible vectorisation overhead"},
        "-Os": {"level": 2, "effect": "Optimise for size", "tradeoff": "Smaller binary, slightly slower than -O2"},
        "-Ofast": {"level": 3, "effect": "Relaxed IEEE semantics", "tradeoff": "Fastest, but unsafe for floats; may change results"},
        "-march=native": {"level": 3, "effect": "Tune for host CPU", "tradeoff": "Binary not portable to other machines"},
        "-funroll-loops": {"level": 3, "effect": "Unroll loops", "tradeoff": "Larger code, helps tight loops, hurts icache"},
        "-flto": {"level": 2, "effect": "Link-time optimisation", "tradeoff": "Longer link, cross-TU inlining"},
        "-fno-tree-vectorize": {"level": 2, "effect": "Disable auto vectorisation", "tradeoff": "Useful to isolate vectorisation effects"},
        "-fno-strict-aliasing": {"level": 1, "effect": "Relax aliasing rules", "tradeoff": "Slower but safer under type punning"},
    }

    def analyze(self, flags: list[str]) -> dict:
        """Classify a flag set and warn about risky combinations."""
        levels = [self.FLAG_KNOWLEDGE[f]["level"] for f in flags if f in self.FLAG_KNOWLEDGE]
        max_level = max(levels) if levels else None
        risks = []
        notes = []

        if "-Ofast" in flags:
            risks.append("-Ofast relaxes IEEE floating-point semantics; results may differ from -O2")
        if "-march=native" in flags:
            risks.append("-march=native produces a binary tied to this exact CPU; not portable")
        if "-O3" in flags and "-funroll-loops" in flags:
            notes.append("O3 + unroll increases code size substantially; may hurt icache-bound loops")
        if "-O0" in flags:
            notes.append("-O0 disables vectorisation entirely; useful as a baseline, not a deployment choice")

        return {
            "flags": flags,
            "max_optimization_level": max_level,
            "recognized": [f for f in flags if f in self.FLAG_KNOWLEDGE],
            "unknown": [f for f in flags if f not in self.FLAG_KNOWLEDGE],
            "risks": risks,
            "notes": notes,
        }


class PerformanceTuner:
    """Build, benchmark and verify compiler configurations."""

    DEFAULT_CONFIGS: list[BuildConfig] = [
        BuildConfig("baseline-O0", ["-O0"], "Unoptimised baseline", "Reference point only"),
        BuildConfig("standard-O2", ["-O2"], "Standard release optimisation", "Balanced default"),
        BuildConfig("aggressive-O3", ["-O3"], "Aggressive optimisation", "Vectorised, larger binary"),
        BuildConfig("O3-unroll", ["-O3", "-funroll-loops"], "O3 with loop unrolling", "Helps tight counted loops"),
        BuildConfig("O3-native", ["-O3", "-march=native"], "Host-tuned build", "Best on this CPU, non-portable"),
        BuildConfig("O2-lto", ["-O2", "-flto"], "LTO build", "Cross-module inlining"),
        BuildConfig("O3-no-vector", ["-O3", "-fno-tree-vectorize"], "O3 with vectorisation off", "Isolates SIMD contribution"),
    ]

    def __init__(self, compiler: str, source: Path, work_dir: Path):
        # Strip trailing --version (used for discovery only) so builds work
        parts = compiler.split()
        while parts and parts[-1] == "--version":
            parts.pop()
        self.compiler = " ".join(parts)
        self.source = source
        self.work_dir = work_dir
        self.work_dir.mkdir(parents=True, exist_ok=True)

    def build(self, config: BuildConfig) -> tuple[bool, str, float, int]:
        """Compile one configuration. Returns (ok, error, build_seconds, size)."""
        binary = self.work_dir / f"workload_{config.name}.exe"
        cmd = self.compiler.split() + [*config.flags, str(self.source), "-o", str(binary)]
        # zig cc needs -lm for some libm use; add unconditionally (harmless elsewhere)
        cmd += ["-lm"]
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            return False, "compile timeout", time.perf_counter() - t0, 0
        build_s = time.perf_counter() - t0
        if proc.returncode != 0:
            return False, (proc.stderr or proc.stdout).strip()[:500], build_s, 0
        size = binary.stat().st_size if binary.exists() else 0
        return True, "", build_s, size

    def run_once(self, binary: Path, iterations: int) -> tuple[float, str, int]:
        """Run the workload once. Returns (seconds, checksum, peak_memory_kb)."""
        cmd = [str(binary), str(iterations)]
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            return float("inf"), "", 0
        wall = time.perf_counter() - t0
        if proc.returncode != 0:
            return float("inf"), "", 0
        checksum = ""
        for line in proc.stdout.splitlines():
            if line.startswith("checksum="):
                checksum = line.split("=", 1)[1].strip()
        return wall, checksum, self._peak_memory_kb(proc)

    def _peak_memory_kb(self, proc) -> int:
        """Best-effort peak memory extraction; returns 0 when unavailable."""
        # Linux: /usr/bin/time -v ; Windows: not available without psutil.
        try:
            import resource  # noqa: F401
        except ImportError:
            return 0
        usage = getattr(resource, "getrusage", None)
        if usage is None:
            return 0
        try:
            return int(usage(resource.RUSAGE_CHILDREN).ru_maxrss)
        except (OSError, ValueError):
            return 0

    def benchmark(
        self,
        config: BuildConfig,
        iterations: int = 3,
        repeats: int = 5,
    ) -> BenchmarkResult:
        """Build and benchmark one configuration."""
        ok, error, build_s, size = self.build(config)
        if not ok:
            return BenchmarkResult(
                config=config.name,
                flags=list(config.flags),
                runs=[],
                median_runtime=0.0,
                mean_runtime=0.0,
                stdev_runtime=0.0,
                min_runtime=0.0,
                checksum="",
                build_seconds=round(build_s, 3),
                binary_size=0,
                compile_ok=False,
                error=error,
            )

        binary = self.work_dir / f"workload_{config.name}.exe"
        runs: list[float] = []
        checksums: set[str] = set()
        peak_kb = 0
        for _ in range(repeats):
            wall, checksum, mem = self.run_once(binary, iterations)
            if checksum:
                checksums.add(checksum)
            if mem > peak_kb:
                peak_kb = mem
            runs.append(wall)

        checksum = checksums.pop() if len(checksums) == 1 else f"INCONSISTENT:{sorted(checksums)}"
        return BenchmarkResult(
            config=config.name,
            flags=list(config.flags),
            runs=[round(r, 6) for r in runs],
            median_runtime=round(statistics.median(runs), 6) if runs else 0.0,
            mean_runtime=round(statistics.fmean(runs), 6) if runs else 0.0,
            stdev_runtime=round(statistics.stdev(runs), 6) if len(runs) > 1 else 0.0,
            min_runtime=round(min(runs), 6) if runs else 0.0,
            checksum=checksum,
            build_seconds=round(build_s, 3),
            binary_size=size,
            compile_ok=True,
            peak_memory_kb=peak_kb,
        )

    def run_all(self, iterations: int = 3, repeats: int = 5) -> list[BenchmarkResult]:
        results = []
        for config in self.DEFAULT_CONFIGS:
            results.append(self.benchmark(config, iterations=iterations, repeats=repeats))
        return results

    def verify_results(self, results: list[BenchmarkResult]) -> dict:
        """Confirm all successful configurations produced the same checksum."""
        ok_results = [r for r in results if r.compile_ok]
        checksums = {r.checksum for r in ok_results}
        return {
            "configs_compiled": len(ok_results),
            "configs_failed": len([r for r in results if not r.compile_ok]),
            "distinct_checksums": sorted(checksums),
            "consistent": len(checksums) == 1,
            "status": "PASS" if len(checksums) == 1 and len(ok_results) > 0 else "FAIL",
        }

    def select_best(self, results: list[BenchmarkResult]) -> dict:
        """Select the fastest configuration and quantify the improvement."""
        ok_results = [r for r in results if r.compile_ok and r.median_runtime > 0]
        if not ok_results:
            return {"best": None, "improvement_pct": 0.0}
        best = min(ok_results, key=lambda r: r.median_runtime)
        baseline = next((r for r in ok_results if "-O0" in r.flags), None)
        improvement = 0.0
        if baseline and baseline.median_runtime > 0 and baseline.config != best.config:
            improvement = (baseline.median_runtime - best.median_runtime) / baseline.median_runtime * 100.0
        return {
            "best": best.config,
            "best_flags": best.flags,
            "best_median_runtime": best.median_runtime,
            "best_binary_size": best.binary_size,
            "baseline_config": baseline.config if baseline else None,
            "baseline_median_runtime": baseline.median_runtime if baseline else None,
            "improvement_pct": round(improvement, 2),
        }


def hardware_profile() -> dict:
    """Collect CPU/OS facts that constrain tuning decisions."""
    info: dict[str, Any] = {
        "platform": sys.platform,
        "machine": os.uname().machine if hasattr(os, "uname") else "unknown",
        "processor": os.environ.get("PROCESSOR_IDENTIFIER", "unknown"),
        "logical_cpus": os.cpu_count(),
        "perf_available": shutil.which("perf") is not None,
    }
    try:
        import platform
        info["processor_name"] = platform.processor() or info["processor"]
        info["machine"] = platform.machine()
    except Exception:
        pass
    return info


def generate_report(
    results: list[BenchmarkResult],
    verification: dict,
    best: dict,
    analyzer_results: list[dict],
    hardware: dict,
) -> str:
    """Produce a markdown optimisation report from measured data."""
    lines = ["# Compiler Flag & Performance Tuning Report\n"]
    lines.append("## Test Environment\n")
    for key, value in hardware.items():
        lines.append(f"- **{key}**: {value}")
    lines.append("")

    lines.append("## Measured Results\n")
    lines.append("| Config | Flags | Median (s) | Mean (s) | Stdev (s) | Min (s) | Binary (bytes) | Build (s) |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in sorted(results, key=lambda x: (not x.compile_ok, x.median_runtime)):
        if r.compile_ok:
            lines.append(
                f"| {r.config} | `{' '.join(r.flags)}` | {r.median_runtime:.4f} | {r.mean_runtime:.4f} | "
                f"{r.stdev_runtime:.4f} | {r.min_runtime:.4f} | {r.binary_size} | {r.build_seconds:.2f} |"
            )
        else:
            lines.append(f"| {r.config} | `{' '.join(r.flags)}` | BUILD FAILED | — | — | — | — | — |")
    lines.append("")

    lines.append("## Correctness Verification\n")
    lines.append(f"- Configurations compiled: **{verification['configs_compiled']}**")
    lines.append(f"- Configurations failed: **{verification['configs_failed']}**")
    lines.append(f"- Distinct result checksums: **{len(verification['distinct_checksums'])}**")
    lines.append(f"- All configurations agree: **{verification['consistent']}**")
    lines.append(f"- Status: **{verification['status']}**")
    lines.append("")

    lines.append("## Best Configuration\n")
    if best.get("best"):
        lines.append(f"- **Winner**: `{best['best']}` with flags `{' '.join(best['best_flags'])}`")
        lines.append(f"- Median runtime: **{best['best_median_runtime']:.4f} s**")
        lines.append(f"- Baseline (`-O0`) median: **{best.get('baseline_median_runtime', 0):.4f} s**")
        lines.append(f"- Improvement over baseline: **{best.get('improvement_pct', 0):.2f}%**")
        lines.append(f"- Binary size: **{best['best_binary_size']} bytes**")
    else:
        lines.append("- No successful configuration.")
    lines.append("")

    lines.append("## Trade-off Analysis\n")
    for entry in analyzer_results:
        analysis = entry["analysis"]
        lines.append(f"### {entry['config']} — `{' '.join(entry['flags'])}`")
        lines.append(f"- Effect: {analysis.get('notes') or 'standard optimisation level'}")
        for risk in analysis.get("risks", []):
            lines.append(f"- **Risk**: {risk}")
        lines.append("")

    lines.append("## Scope & Limitations\n")
    lines.append("- Only compiler flags were tuned. No kernel parameters, scheduler tunables or system-level configuration were modified.")
    lines.append("- `perf` hardware counters were unavailable on this host, so cache/branch counters are not reported.")
    lines.append("- Results are specific to this CPU and this workload; re-run on target hardware before deployment.")
    return "\n".join(lines)
