"""Firmware analysis engine for Project 04.

Analyzes C/C++ firmware source for common defects, timing issues,
incorrect register operations, and protocol errors.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Finding:
    file: str
    line: int
    severity: str  # critical, high, medium, low, info
    category: str  # timing, register, protocol, memory, logic, style
    rule: str
    message: str
    snippet: str
    suggestion: str


class FirmwareAnalyzer:
    """Static analysis for embedded C/C++ firmware."""

    def __init__(self, src_dir: Path):
        self.src_dir = src_dir
        self.findings: list[Finding] = []

    def analyze(self) -> list[Finding]:
        self.findings = []
        for ext in ("*.c", "*.h", "*.cpp", "*.hpp"):
            for file in self.src_dir.rglob(ext):
                self._analyze_file(file)
        return self.findings

    def _analyze_file(self, file: Path) -> None:
        try:
            content = file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return
        lines = content.splitlines()
        for i, line in enumerate(lines, 1):
            self._check_line(file, i, line, lines)

    def _check_line(self, file: Path, line_num: int, line: str, all_lines: list[str]) -> None:
        stripped = line.strip()

        # 1. Missing volatile on memory-mapped register access
        if re.search(r'\b(GPIO|UART|SPI|I2C|ADC|TIM|DMA|RCC|NVIC|SCB|SYSTICK|FLASH|PWR)\w*\b', line):
            if 'volatile' not in stripped and '->' in stripped and '=' in stripped:
                self._add(file, line_num, "medium", "register",
                    "missing_volatile", "Register access without volatile qualifier",
                    line, "Add 'volatile' to register pointer or use provided HAL macros")

        # 2. Blocking delay in interrupt context
        if "HAL_Delay" in stripped or "delay(" in stripped or "_delay_" in stripped:
            if self._in_isr_context(all_lines, line_num):
                self._add(file, line_num, "critical", "timing",
                    "blocking_delay_in_isr", "Blocking delay in interrupt context",
                    line, "Use non-blocking timer or flag-based approach in ISR")

        # 3. Unbounded while loop on status register (timeout missing)
        if re.search(r'while\s*\(\s*!\s*\w+\s*&\s*\w+\s*\)', stripped):
            # Check for timeout in surrounding lines
            context = " ".join(all_lines[max(0, line_num-5):line_num+5])
            if "timeout" not in context.lower() and "counter" not in context.lower():
                self._add(file, line_num, "high", "timing",
                    "unbounded_poll", "Polling loop without timeout",
                    line, "Add timeout counter to prevent infinite loop on hardware fault")

        # 4. Incorrect SPI/I2C register sequence
        if "SPI" in stripped and "DR" in stripped and "=" in stripped:
            # Check if TXE checked before write
            context = " ".join(all_lines[max(0, line_num-3):line_num])
            if "TXE" not in context and "SR" not in context:
                self._add(file, line_num, "medium", "protocol",
                    "spi_write_without_txe_check", "SPI DR write without checking TXE flag",
                    line, "Check SR.TXE before writing to DR")

        # 5. I2C start condition without checking bus busy
        if "I2C" in stripped and ("START" in stripped or "CR1" in stripped) and "|=" in stripped:
            context = " ".join(all_lines[max(0, line_num-3):line_num])
            if "BUSY" not in context and "SR2" not in context:
                self._add(file, line_num, "medium", "protocol",
                    "i2c_start_without_busy_check", "I2C START generated without checking bus busy",
                    line, "Check SR2.BUSY before generating START condition")

        # 6. Missing interrupt clear
        if "EXTI" in stripped and "PR" in stripped and "|=" in stripped:
            # This is actually correct - writing 1 clears pending
            pass
        elif "NVIC" in stripped and "ClearPending" in stripped:
            pass
        elif "interrupt" in stripped.lower() and "clear" not in stripped.lower():
            # Heuristic: interrupt handler without clearing source
            if "void" in all_lines[max(0, line_num-3):line_num+1][0] and "Handler" in all_lines[max(0, line_num-3):line_num+1][0]:
                pass  # Could add more sophisticated check

        # 7. Buffer overflow risk - strcpy/strcat/sprintf without bounds
        if re.search(r'\b(strcpy|strcat|sprintf|gets)\s*\(', stripped):
            self._add(file, line_num, "high", "memory",
                "unsafe_string_function", "Unsafe string function (buffer overflow risk)",
                line, "Use strncpy, strncat, snprintf with explicit bounds")

        # 8. Integer overflow in size calculation
        if re.search(r'\w+\s*\*\s*\w+\s*\)', stripped) and "malloc" in " ".join(all_lines[max(0, line_num-2):line_num+2]):
            self._add(file, line_num, "medium", "memory",
                "possible_integer_overflow", "Possible integer overflow in allocation size",
                line, "Check for overflow before multiplication or use calloc")

        # 9. Magic numbers in register configuration
        if re.search(r'=\s*0x[0-9A-Fa-f]{4,}', stripped) and not any(k in stripped for k in ("#define", "const", "enum")):
            self._add(file, line_num, "low", "style",
                "magic_number_register", "Magic number in register configuration",
                line, "Use named constants or HAL macros for register values")

        # 10. Missing memory barrier after peripheral enable
        if "RCC" in stripped and ("EN" in stripped or "ENR" in stripped) and "|=" in stripped:
            context = " ".join(all_lines[line_num:line_num+5])
            if "DSB" not in context and "ISB" not in context and "__DSB" not in context and "__ISB" not in context:
                self._add(file, line_num, "low", "timing",
                    "missing_memory_barrier", "Peripheral clock enable without memory barrier",
                    line, "Add __DSB() after enabling peripheral clock")

        # 11. GPIO speed not configured for high-frequency signals
        if "OSPEEDR" in stripped or "GPIO_Speed" in stripped:
            if "High" not in stripped and "Very_High" not in stripped and "10" not in stripped and "11" not in stripped:
                self._add(file, line_num, "info", "register",
                    "gpio_speed_not_high", "GPIO speed may be too low for signal frequency",
                    line, "Consider setting OSPEEDR to High or Very High for >10MHz signals")

        # 12. Floating input without pull-up/down
        if "MODER" in stripped and "00" in stripped:  # Input mode
            context = " ".join(all_lines[max(0, line_num-3):line_num+3])
            if "PUPDR" not in context and "pull" not in context.lower():
                self._add(file, line_num, "info", "register",
                    "floating_input", "GPIO input without pull-up/down configured",
                    line, "Configure PUPDR to avoid floating input")

    def _in_isr_context(self, lines: list[str], line_num: int) -> bool:
        """Heuristic: check if we're in an interrupt handler."""
        for i in range(max(0, line_num-10), line_num):
            if "Handler" in lines[i] and "void" in lines[i]:
                return True
            if "ISR" in lines[i] or "__irq" in lines[i] or "interrupt" in lines[i].lower():
                return True
        return False

    def _add(self, file: Path, line: int, severity: str, category: str,
             rule: str, message: str, snippet: str, suggestion: str) -> None:
        self.findings.append(Finding(
            file=str(file.relative_to(self.src_dir)),
            line=line,
            severity=severity,
            category=category,
            rule=rule,
            message=message,
            snippet=snippet.strip()[:120],
            suggestion=suggestion
        ))


def generate_report(findings: list[Finding]) -> str:
    """Generate a markdown report from findings."""
    if not findings:
        return "# Firmware Analysis Report\n\nNo issues found.\n"

    by_severity: dict[str, list[Finding]] = {}
    for f in findings:
        by_severity.setdefault(f.severity, []).append(f)

    lines = ["# Firmware Analysis Report\n"]
    for sev in ("critical", "high", "medium", "low", "info"):
        if sev in by_severity:
            lines.append(f"## {sev.upper()} ({len(by_severity[sev])} findings)\n")
            for f in by_severity[sev]:
                lines.append(f"- **{f.file}:{f.line}** [{f.category}/{f.rule}] {f.message}")
                lines.append(f"  ```c\n  {f.snippet}\n  ```")
                lines.append(f"  *Suggestion: {f.suggestion}*\n")
    return "\n".join(lines)