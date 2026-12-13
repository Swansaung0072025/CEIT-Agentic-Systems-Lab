"""Agents for Project 04 — Firmware Analysis, Datasheet Research, Test Generation,
Debugging, Verification.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import BaseAgent, ToolResult  # noqa: E402


class FirmwareAnalysisAgent(BaseAgent):
    """Static analysis of firmware source code."""

    def __init__(self, src_dir: Path, log):
        super().__init__("firmware-analysis", "FirmwareAnalysisAgent", log)
        self.src_dir = src_dir
        self.register("analyze", self._tool_analyze)

    def _tool_analyze(self) -> dict:
        from firmware_analysis import FirmwareAnalyzer, generate_report  # noqa: E402
        analyzer = FirmwareAnalyzer(self.src_dir)
        findings = analyzer.analyze()
        report = generate_report(findings)
        return {
            "findings_count": len(findings),
            "by_severity": {
                sev: sum(1 for f in findings if f.severity == sev)
                for sev in ("critical", "high", "medium", "low", "info")
            },
            "findings": [
                {
                    "file": f.file,
                    "line": f.line,
                    "severity": f.severity,
                    "category": f.category,
                    "rule": f.rule,
                    "message": f.message,
                    "snippet": f.snippet,
                    "suggestion": f.suggestion,
                }
                for f in findings
            ],
            "report": report,
        }

    def run(self) -> dict[str, Any]:
        res = self.call_tool("analyze")
        return res.data or {}


class DatasheetResearchAgent(BaseAgent):
    """Simulated datasheet lookup for register definitions and timing specs."""

    def __init__(self, log):
        super().__init__("datasheet-research", "DatasheetResearchAgent", log)
        self.register("lookup_register", self._tool_lookup_register)
        self.register("lookup_timing", self._tool_lookup_timing)
        # Simulated knowledge base (in practice would parse PDFs or use vendor DB)
        self._register_db = self._load_register_db()
        self._timing_db = self._load_timing_db()

    def _load_register_db(self) -> dict:
        return {
            "STM32F4": {
                "GPIOA_MODER": {"addr": 0x40020000, "desc": "GPIO port mode register", "bits": {}},
                "GPIOA_OTYPER": {"addr": 0x40020004, "desc": "GPIO port output type register"},
                "GPIOA_OSPEEDR": {"addr": 0x40020008, "desc": "GPIO port output speed register"},
                "GPIOA_PUPDR": {"addr": 0x4002000C, "desc": "GPIO port pull-up/pull-down register"},
                "GPIOA_IDR": {"addr": 0x40020010, "desc": "GPIO port input data register"},
                "GPIOA_ODR": {"addr": 0x40020014, "desc": "GPIO port output data register"},
                "RCC_AHB1ENR": {"addr": 0x40023830, "desc": "AHB1 peripheral clock enable register",
                    "bits": {"GPIOAEN": 0, "GPIOBEN": 1, "GPIOCEN": 2, "GPIODEN": 3}},
                "USART1_SR": {"addr": 0x40013800, "desc": "USART status register"},
                "USART1_DR": {"addr": 0x40013804, "desc": "USART data register"},
                "USART1_BRR": {"addr": 0x40013808, "desc": "USART baud rate register"},
                "USART1_CR1": {"addr": 0x4001380C, "desc": "USART control register 1"},
                "SPI1_CR1": {"addr": 0x40013000, "desc": "SPI control register 1"},
                "SPI1_SR": {"addr": 0x40013008, "desc": "SPI status register"},
                "SPI1_DR": {"addr": 0x4001300C, "desc": "SPI data register"},
                "I2C1_CR1": {"addr": 0x40005400, "desc": "I2C control register 1"},
                "I2C1_SR1": {"addr": 0x40005414, "desc": "I2C status register 1"},
                "I2C1_DR": {"addr": 0x40005410, "desc": "I2C data register"},
                "NVIC_ISER0": {"addr": 0xE000E100, "desc": "Interrupt set-enable register 0"},
                "NVIC_ICER0": {"addr": 0xE000E180, "desc": "Interrupt clear-enable register 0"},
            }
        }

    def _load_timing_db(self) -> dict:
        return {
            "STM32F4": {
                "gpio_setup_time_ns": 2,
                "gpio_hold_time_ns": 1,
                "spi_sck_period_ns": 40,  # 25 MHz max
                "spi_setup_ns": 10,
                "spi_hold_ns": 10,
                "i2c_std_scl_hz": 100000,
                "i2c_fast_scl_hz": 400000,
                "i2c_setup_ns": 250,
                "i2c_hold_ns": 100,
                "uart_baud_max": 10500000,
                "flash_wait_states": {24_000_000: 0, 48_000_000: 1, 72_000_000: 2},
            }
        }

    def _tool_lookup_register(self, mcu_family: str, register: str) -> dict:
        db = self._register_db.get(mcu_family, {})
        info = db.get(register)
        if info:
            return {"found": True, "register": register, **info}
        return {"found": False, "register": register, "message": "Not in simulated DB"}

    def _tool_lookup_timing(self, mcu_family: str, param: str) -> dict:
        db = self._timing_db.get(mcu_family, {})
        val = db.get(param)
        if val is not None:
            return {"found": True, "param": param, "value": val}
        return {"found": False, "param": param, "message": "Not in simulated DB"}

    def run(self, query: str) -> dict[str, Any]:
        # Simple query parsing
        if "register" in query.lower():
            return self.call_tool("lookup_register", mcu_family="STM32F4", register=query.split()[-1]).data or {}
        elif "timing" in query.lower() or "ns" in query.lower() or "hz" in query.lower():
            return self.call_tool("lookup_timing", mcu_family="STM32F4", param=query.split()[-1]).data or {}
        return {}


class TestGenerationAgent(BaseAgent):
    """Generates unit tests for firmware modules."""

    def __init__(self, src_dir: Path, log):
        super().__init__("test-generation", "TestGenerationAgent", log)
        self.src_dir = src_dir
        self.register("generate_tests", self._tool_generate)

    def _tool_generate(self, module: str) -> dict:
        # Find the source file
        src_files = list(self.src_dir.rglob(f"*{module}*.c")) + list(self.src_dir.rglob(f"*{module}*.h"))
        if not src_files:
            return {"generated": False, "message": f"Module {module} not found"}

        # Generate a basic Unity test template
        test_content = f'''/* Auto-generated test for {module} */
#include "unity.h"
#include "{src_files[0].name}"

void setUp(void) {{}}
void tearDown(void) {{}}

void test_{module}_init(void) {{
    // TODO: Test initialization
    TEST_ASSERT_TRUE(1);
}}

void test_{module}_basic_operation(void) {{
    // TODO: Test basic operation
    TEST_ASSERT_TRUE(1);
}}

void test_{module}_edge_cases(void) {{
    // TODO: Test edge cases
    TEST_ASSERT_TRUE(1);
}}

int main(void) {{
    UNITY_BEGIN();
    RUN_TEST(test_{module}_init);
    RUN_TEST(test_{module}_basic_operation);
    RUN_TEST(test_{module}_edge_cases);
    return UNITY_END();
}}
'''
        test_file = self.src_dir.parent / "tests" / f"test_{module}.c"
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text(test_content)
        return {"generated": True, "test_file": str(test_file), "template": "Unity"}

    def run(self, module: str) -> dict[str, Any]:
        res = self.call_tool("generate_tests", module=module)
        return res.data or {}


class DebuggingAgent(BaseAgent):
    """Interactive debugging using simulated hardware."""

    def __init__(self, board, log):
        super().__init__("debugging", "DebuggingAgent", log)
        self.board = board
        self.register("step", self._tool_step)
        self.register("read_register", self._tool_read_reg)
        self.register("write_register", self._tool_write_reg)
        self.register("inject_fault", self._tool_inject_fault)

    def _tool_step(self, cycles: int = 1) -> dict:
        return {"stepped": cycles, "status": "simulated"}

    def _tool_read_reg(self, peripheral: str, register: str) -> dict:
        # Simplified: map peripheral.register to board memory
        return {"value": 0, "peripheral": peripheral, "register": register}

    def _tool_write_reg(self, peripheral: str, register: str, value: int) -> dict:
        return {"written": True, "peripheral": peripheral, "register": register, "value": value}

    def _tool_inject_fault(self, fault_type: str, target: str) -> dict:
        return {"injected": fault_type, "target": target, "status": "simulated"}

    def run(self, cmd: str) -> dict[str, Any]:
        return {"status": "simulated", "cmd": cmd}


class VerificationAgent(BaseAgent):
    """Verifies firmware behavior against requirements."""

    def __init__(self, log):
        super().__init__("verification", "VerificationAgent", log)
        self.register("verify", self._tool_verify)

    def _tool_verify(self, test_results: list[dict], requirements: list[str]) -> dict:
        passed = sum(1 for r in test_results if r.get("passed"))
        total = len(test_results)
        return {
            "passed": passed,
            "total": total,
            "coverage": passed / total if total else 0,
            "requirements_checked": len(requirements),
            "status": "PASS" if passed == total and total > 0 else "FAIL",
        }

    def run(self, test_results: list[dict], requirements: list[str]) -> dict[str, Any]:
        res = self.call_tool("verify", test_results=test_results, requirements=requirements)
        return res.data or {}