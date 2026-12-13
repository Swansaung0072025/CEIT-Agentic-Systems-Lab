"""Agents for Project 05 — Hardware Specification, RTL Design, Testbench Generation,
Verification, Debugging.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import BaseAgent, ToolResult  # noqa: E402


class HardwareSpecificationAgent(BaseAgent):
    """Parses natural language hardware specifications into structured requirements."""

    def __init__(self, log):
        super().__init__("hardware-spec", "HardwareSpecificationAgent", log)
        self.register("parse_spec", self._tool_parse)

    def _tool_parse(self, spec: str) -> dict:
        # Extract key information from natural language
        spec_lower = spec.lower()
        module_type = "unknown"
        features = []
        constraints = {}

        if "alu" in spec_lower or "arithmetic logic" in spec_lower:
            module_type = "alu"
            features = ["add", "sub", "and", "or", "xor", "shift"]
        elif "counter" in spec_lower:
            module_type = "counter"
            features = ["enable", "reset", "load"]
        elif "fsm" in spec_lower or "finite state" in spec_lower or "state machine" in spec_lower:
            module_type = "fsm"
            features = ["states", "transitions"]
        elif "register file" in spec_lower or "regfile" in spec_lower:
            module_type = "regfile"
            features = ["read_ports", "write_port"]

        # Extract bit-width
        import re
        width_match = re.search(r'(\d+)[-\s]?bit', spec_lower)
        if width_match:
            constraints["width"] = int(width_match.group(1))

        # Extract clock frequency
        freq_match = re.search(r'(\d+)\s*(mhz|ghz|khz)', spec_lower)
        if freq_match:
            constraints["frequency"] = f"{freq_match.group(1)} {freq_match.group(2)}"

        return {
            "module_type": module_type,
            "features": features,
            "constraints": constraints,
            "original_spec": spec,
        }

    def run(self, spec: str) -> dict[str, Any]:
        res = self.call_tool("parse_spec", spec=spec)
        return res.data or {}


class RTLDesignAgent(BaseAgent):
    """Generates RTL modules from structured specifications."""

    def __init__(self, log):
        super().__init__("rtl-design", "RTLDesignAgent", log)
        self.register("generate", self._tool_generate)

    def _tool_generate(self, spec: dict) -> dict:
        from rtl_sim import Simulator, generate_rtl  # noqa: E402

        sim = Simulator()
        module = generate_rtl(sim, spec["original_spec"])

        # Generate pseudo-Verilog for documentation
        verilog = self._generate_verilog(module, spec)

        return {
            "module_name": module.name,
            "ports": {name: {"width": sig.width, "dir": "in" if sig.is_input else "out" if sig.is_output else "reg" if sig.is_reg else "wire"}
                      for name, sig in module.ports.items()},
            "verilog": verilog,
            "simulator": "Python RTL simulator (Verilator/Yosys not on host)",
        }

    def _generate_verilog(self, module, spec: dict) -> str:
        lines = [f"module {module.name} ("]
        port_lines = []
        for name, sig in module.ports.items():
            direction = "input" if sig.is_input else "output" if sig.is_output else "reg" if sig.is_reg else "wire"
            width = f"[{sig.width-1}:0] " if sig.width > 1 else ""
            port_lines.append(f"    {direction} {width}{name}")
        lines.append(",\n".join(port_lines))
        lines.append(");")
        lines.append("")
        lines.append("    // Auto-generated from natural language spec")
        lines.append(f"    // Spec: {spec['original_spec'][:80]}...")
        lines.append("")
        lines.append("    // Implementation would go here")
        lines.append("endmodule")
        return "\n".join(lines)

    def run(self, spec: dict) -> dict[str, Any]:
        res = self.call_tool("generate", spec=spec)
        return res.data or {}


class TestbenchGenerationAgent(BaseAgent):
    """Generates testbenches for RTL modules."""

    def __init__(self, log):
        super().__init__("testbench-gen", "TestbenchGenerationAgent", log)
        self.register("generate", self._tool_generate)

    def _tool_generate(self, module_name: str, test_cases: list[dict]) -> dict:
        # Generate a Python testbench using the simulator
        tb = f'''"""Auto-generated testbench for {module_name}."""
from rtl_sim import Simulator

def test_{module_name}():
    sim = Simulator()
    # Module instantiation would go here
    # For now, test the ALU as example
    from rtl_sim import ALU
    alu = ALU(sim, "{module_name}")

    # Test cases
    for tc in {test_cases}:
        alu.a.set(tc["a"])
        alu.b.set(tc["b"])
        alu.op.set(tc["op"])
        sim.step()
        assert alu.result.get() == tc["expected"], f"ALU {{tc}} failed"

    print(f"{module_name} testbench PASS")

if __name__ == "__main__":
    test_{module_name}()
'''
        return {
            "testbench": tb,
            "framework": "Python RTL simulator",
            "test_cases": len(test_cases),
        }

    def run(self, module_name: str, test_cases: list[dict]) -> dict[str, Any]:
        res = self.call_tool("generate", module_name=module_name, test_cases=test_cases)
        return res.data or {}


class VerificationAgent(BaseAgent):
    """Verifies RTL designs through simulation."""

    def __init__(self, log):
        super().__init__("verification", "VerificationAgent", log)
        self.register("verify", self._tool_verify)

    def _tool_verify(self, module, test_vectors: list[dict]) -> dict:
        passed = 0
        failed = 0
        details = []

        for tv in test_vectors:
            # Apply inputs
            for port, val in tv.get("inputs", {}).items():
                if hasattr(module, port):
                    getattr(module, port).set(val)

            # Step simulation
            module.sim.step()

            # Check outputs
            ok = True
            for port, expected in tv.get("outputs", {}).items():
                if hasattr(module, port):
                    actual = getattr(module, port).get()
                    if actual != expected:
                        ok = False
                        details.append(f"{port}: expected {expected}, got {actual}")

            if ok:
                passed += 1
            else:
                failed += 1
                details.append(f"FAIL: {tv}")

        return {
            "passed": passed,
            "failed": failed,
            "total": len(test_vectors),
            "coverage": passed / len(test_vectors) if test_vectors else 0,
            "details": details,
        }

    def run(self, module, test_vectors: list[dict]) -> dict[str, Any]:
        res = self.call_tool("verify", module=module, test_vectors=test_vectors)
        return res.data or {}


class DebuggingAgent(BaseAgent):
    """Debugs failing RTL simulations."""

    def __init__(self, log):
        super().__init__("debugging", "DebuggingAgent", log)
        self.register("trace", self._tool_trace)

    def _tool_trace(self, module, test_vector: dict, max_cycles: int = 10) -> dict:
        trace = []
        # Apply inputs
        for port, val in test_vector.get("inputs", {}).items():
            if hasattr(module, port):
                getattr(module, port).set(val)

        for cycle in range(max_cycles):
            state = {"cycle": cycle}
            for name, sig in module.sim.signals.items():
                state[name] = sig.get()
            trace.append(state)
            module.sim.step()

        return {
            "trace": trace,
            "cycles": max_cycles,
        }

    def run(self, module, test_vector: dict) -> dict[str, Any]:
        res = self.call_tool("trace", module=module, test_vector=test_vector)
        return res.data or {}