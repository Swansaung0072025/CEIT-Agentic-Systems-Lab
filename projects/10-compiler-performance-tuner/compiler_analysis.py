"""Static analysis for compiler optimization opportunities in C/C++ code.

Analyzes source code to identify patterns that benefit from specific
compiler flags, without requiring actual compilation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class FlagRecommendation:
    flag: str
    category: str  # optimization, vectorization, security, debug, architecture
    description: str
    confidence: float
    evidence: list[str]
    applies_to: list[str]  # file patterns


class WorkloadAnalyzer:
    """Analyzes C/C++ workloads for optimization opportunities."""

    def __init__(self, src_dir: Path):
        self.src_dir = src_dir
        self.files: list[Path] = []
        self._collect_files()

    def _collect_files(self) -> None:
        for ext in (".c", ".cpp", ".cc", ".cxx", ".h", ".hpp"):
            self.files.extend(self.src_dir.rglob(f"*{ext}"))

    def analyze(self) -> dict[str, Any]:
        """Run all analysis passes."""
        results = {
            "files_analyzed": len(self.files),
            "recommendations": [],
            "summary": {
                "optimization": 0,
                "vectorization": 0,
                "security": 0,
                "debug": 0,
                "architecture": 0,
            },
        }

        for file in self.files:
            file_recs = self._analyze_file(file)
            results["recommendations"].extend(file_recs)

        for rec in results["recommendations"]:
            results["summary"][rec.category] += 1

        return results

    def _analyze_file(self, file: Path) -> list[FlagRecommendation]:
        try:
            content = file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return []

        recs = []
        lines = content.splitlines()

        # 1. Hot loops -> -O3, -funroll-loops
        if self._has_hot_loops(content):
            recs.append(FlagRecommendation(
                flag="-O3",
                category="optimization",
                description="Aggressive optimization including loop unrolling",
                confidence=0.8,
                evidence=["Contains nested loops suitable for unrolling"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))
            recs.append(FlagRecommendation(
                flag="-funroll-loops",
                category="optimization",
                description="Explicitly unroll loops",
                confidence=0.7,
                evidence=["Loops with constant trip counts detected"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))

        # 2. Floating-point heavy -> -ffast-math
        if self._is_fp_heavy(content):
            recs.append(FlagRecommendation(
                flag="-ffast-math",
                category="optimization",
                description="Relax IEEE 754 compliance for faster FP math",
                confidence=0.6,
                evidence=["Heavy floating-point arithmetic detected"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))

        # 3. Vectorization candidates -> -ftree-vectorize, -march=native
        if self._has_vectorizable_patterns(content):
            recs.append(FlagRecommendation(
                flag="-ftree-vectorize",
                category="vectorization",
                description="Enable automatic loop vectorization",
                confidence=0.75,
                evidence=["Simple loops with array access patterns detected"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))
            recs.append(FlagRecommendation(
                flag="-march=native",
                category="architecture",
                description="Optimize for local CPU instruction set (AVX2, AVX-512, etc.)",
                confidence=0.7,
                evidence=["Code may benefit from SIMD instructions"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))

        # 4. Large functions -> -finline-functions
        if self._has_large_functions(content):
            recs.append(FlagRecommendation(
                flag="-finline-functions",
                category="optimization",
                description="Inline functions at -O2/-O3",
                confidence=0.65,
                evidence=["Multiple small functions that could benefit from inlining"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))

        # 5. String/format operations -> -fprintf-return-value
        if self._has_printf_family(content):
            recs.append(FlagRecommendation(
                flag="-Wformat=2",
                category="security",
                description="Extra format string checks",
                confidence=0.5,
                evidence=["printf/scanf family usage detected"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))

        # 6. Pointer-heavy -> -fstrict-aliasing
        if self._has_pointer_arithmetic(content):
            recs.append(FlagRecommendation(
                flag="-fstrict-aliasing",
                category="optimization",
                description="Assume strict aliasing rules for better optimization",
                confidence=0.5,
                evidence=["Pointer casts and arithmetic detected"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))

        # 7. Recursion -> -foptimize-sibling-calls
        if self._has_tail_recursion(content):
            recs.append(FlagRecommendation(
                flag="-foptimize-sibling-calls",
                category="optimization",
                description="Optimize tail recursion",
                confidence=0.55,
                evidence=["Tail-recursive patterns detected"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))

        # 8. Profile-guided optimization potential
        if self._has_hot_paths(content):
            recs.append(FlagRecommendation(
                flag="-fprofile-generate / -fprofile-use",
                category="optimization",
                description="Profile-guided optimization (PGO)",
                confidence=0.4,
                evidence=["Clear hot/cold path separation possible"],
                applies_to=[str(file.relative_to(self.src_dir))]
            ))

        # 9. LTO potential
        if len(self.files) > 1:
            recs.append(FlagRecommendation(
                flag="-flto",
                category="optimization",
                description="Link-time optimization across translation units",
                confidence=0.7,
                evidence=[f"Project has {len(self.files)} source files"],
                applies_to=[str(f.relative_to(self.src_dir)) for f in self.files]
            ))

        return recs

    def _has_hot_loops(self, content: str) -> bool:
        # Nested loops, loops with array access
        nested = re.search(r'for\s*\([^)]*\)\s*\{[^}]*for\s*\([^)]*\)', content)
        array_loop = re.search(r'for\s*\([^)]*\)\s*\{[^}]*\w+\s*\[\s*\w+\s*\]', content)
        return bool(nested or array_loop)

    def _is_fp_heavy(self, content: str) -> bool:
        fp_ops = len(re.findall(r'\b(float|double)\b', content))
        fp_math = len(re.findall(r'\b(sin|cos|tan|sqrt|exp|log|pow|fabs|fmod)\b', content))
        return fp_ops > 5 or fp_math > 2

    def _has_vectorizable_patterns(self, content: str) -> bool:
        # Simple loops with consecutive array access
        patterns = [
            r'for\s*\([^)]*\)\s*\{[^}]*\w+\s*\[\s*i\s*\]\s*=',
            r'for\s*\([^)]*\)\s*\{[^}]*\w+\s*\+=\s*\w+\s*\[\s*i\s*\]',
        ]
        return any(re.search(p, content) for p in patterns)

    def _has_large_functions(self, content: str) -> bool:
        # Count functions and their sizes
        func_pattern = r'\b\w+\s+\w+\s*\([^)]*\)\s*\{'
        funcs = re.findall(func_pattern, content)
        return len(funcs) > 3

    def _has_printf_family(self, content: str) -> bool:
        return bool(re.search(r'\b(printf|scanf|fprintf|fscanf|sprintf|snprintf)\s*\(', content))

    def _has_pointer_arithmetic(self, content: str) -> bool:
        return bool(re.search(r'\b\w+\s*\+\s*\d+', content)) or \
               bool(re.search(r'\b\w+\s*->\s*\w+', content))

    def _has_tail_recursion(self, content: str) -> bool:
        # Simple heuristic: function calls itself as last statement
        func_names = re.findall(r'\b(\w+)\s*\([^)]*\)\s*\{', content)
        for name in func_names:
            if re.search(rf'return\s+{name}\s*\(', content):
                return True
        return False

    def _has_hot_paths(self, content: str) -> bool:
        # Branches with clear hot/cold
        return bool(re.search(r'if\s*\([^)]*\)\s*\{[^}]*\}.*else\s*\{', content))


class FlagOptimizer:
    """Generates compiler flag combinations for testing."""

    GCC_FLAGS = {
        "optimization": ["-O0", "-O1", "-O2", "-O3", "-Os", "-Ofast"],
        "architecture": ["-march=native", "-mtune=native", "-mavx2", "-mavx512f"],
        "vectorization": ["-ftree-vectorize", "-fno-tree-vectorize", "-fvect-cost-model=dynamic"],
        "loop": ["-funroll-loops", "-fno-unroll-loops", "-fpeel-loops"],
        "inline": ["-finline-functions", "-finline-small-functions", "-fno-inline"],
        "math": ["-ffast-math", "-fno-fast-math", "-fno-math-errno"],
        "lto": ["-flto", "-fno-lto", "-flto=auto"],
        "security": ["-fstack-protector-strong", "-D_FORTIFY_SOURCE=2", "-fPIE"],
        "debug": ["-g", "-g0", "-Og"],
    }

    @classmethod
    def generate_combinations(cls, base: str = "-O2", max_combos: int = 8) -> list[list[str]]:
        """Generate flag combinations for benchmarking."""
        combos = [[base]]

        # Add optimization levels
        for opt in ["-O1", "-O2", "-O3", "-Os", "-Ofast"]:
            if opt != base:
                combos.append([opt])

        # Add architecture-specific
        combos.append([base, "-march=native"])
        combos.append([base, "-march=native", "-mtune=native"])

        # Add vectorization
        combos.append([base, "-ftree-vectorize"])
        combos.append([base, "-march=native", "-ftree-vectorize"])

        # Add LTO
        combos.append([base, "-flto"])
        combos.append([base, "-flto", "-march=native"])

        # Add fast math
        combos.append([base, "-ffast-math"])
        combos.append([base, "-Ofast"])  # includes -ffast-math

        return combos[:max_combos]

    @classmethod
    def explain_flags(cls, flags: list[str]) -> dict[str, str]:
        """Explain what each flag does."""
        explanations = {
            "-O0": "No optimization (debug default)",
            "-O1": "Basic optimization",
            "-O2": "Standard optimization (recommended for release)",
            "-O3": "Aggressive optimization (may increase code size)",
            "-Os": "Optimize for size",
            "-Ofast": "Aggressive + -ffast-math + non-standard optimizations",
            "-march=native": "Use all instructions supported by local CPU",
            "-mtune=native": "Tune for local CPU without using new instructions",
            "-ftree-vectorize": "Enable automatic loop vectorization",
            "-funroll-loops": "Unroll loops with known trip counts",
            "-finline-functions": "Inline functions at -O2/-O3",
            "-flto": "Link-time optimization across TUs",
            "-ffast-math": "Relax IEEE 754 for faster FP math",
            "-fstack-protector-strong": "Stack smashing protection",
            "-D_FORTIFY_SOURCE=2": "Buffer overflow checks for string/memory functions",
            "-fPIE": "Position-independent executable (ASLR)",
        }
        return {f: explanations.get(f, "No description available") for f in flags}


def generate_report(analysis: dict[str, Any]) -> str:
    """Generate markdown report from analysis."""
    lines = [
        "# Compiler Flag Analysis Report",
        "",
        f"**Files analyzed:** {analysis['files_analyzed']}",
        f"**Total recommendations:** {len(analysis['recommendations'])}",
        "",
        "## Summary by Category",
        ""
    ]
    for cat, count in analysis["summary"].items():
        lines.append(f"- {cat.capitalize()}: {count}")

    lines.extend(["", "## Recommendations", ""])

    for rec in analysis["recommendations"]:
        lines.append(f"### {rec.flag} ({rec.category})")
        lines.append(f"- **Confidence:** {rec.confidence:.0%}")
        lines.append(f"- **Description:** {rec.description}")
        lines.append(f"- **Evidence:** {'; '.join(rec.evidence)}")
        lines.append(f"- **Applies to:** {', '.join(rec.applies_to)}")
        lines.append("")

    return "\n".join(lines)