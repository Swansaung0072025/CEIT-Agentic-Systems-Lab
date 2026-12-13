"""Tests for Project 05 — Natural-Language-to-RTL Design & Verification Agent."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shared.agent_runtime import ExecutionLog  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rtl_sim import (  # noqa: E402
    Simulator, ALU, Counter, FSM, RegisterFile, LogicValue,
    generate_alu, generate_counter, generate_fsm, generate_register_file,
    parse_spec
)
from agents import (  # noqa: E402
    HardwareSpecificationAgent,
    RTLDesignAgent,
    TestbenchGenerationAgent,
    VerificationAgent,
    DebuggingAgent,
)


def test_logic_value() -> None:
    assert LogicValue.ZERO == 0
    assert LogicValue.ONE == 1
    assert int(LogicValue.ONE) == 1
    assert int(LogicValue.ZERO) == 0
    assert ~LogicValue.ZERO == LogicValue.ONE
    assert ~LogicValue.ONE == LogicValue.ZERO
    assert LogicValue.ONE & LogicValue.ZERO == LogicValue.ZERO
    assert LogicValue.ONE | LogicValue.ZERO == LogicValue.ONE
    assert LogicValue.ONE ^ LogicValue.ZERO == LogicValue.ONE


def test_alu() -> None:
    sim = Simulator()
    alu = ALU(sim, "alu")
    # Test ADD
    alu.a.set(10)
    alu.b.set(5)
    alu.op.set(0)
    sim.step()
    assert alu.result.get() == 15
    assert alu.zero.get() == 0
    assert alu.carry.get() == 0
    # Test ADD with carry
    alu.a.set(255)
    alu.b.set(1)
    alu.op.set(0)
    sim.step()
    assert alu.result.get() == 0
    assert alu.carry.get() == 1
    # Test SUB
    alu.a.set(10)
    alu.b.set(5)
    alu.op.set(1)
    sim.step()
    assert alu.result.get() == 5
    # Test AND
    alu.a.set(15)
    alu.b.set(7)
    alu.op.set(2)
    sim.step()
    assert alu.result.get() == 7
    # Test OR
    alu.a.set(15)
    alu.b.set(8)
    alu.op.set(3)
    sim.step()
    assert alu.result.get() == 15
    # Test XOR
    alu.a.set(15)
    alu.b.set(7)
    alu.op.set(4)
    sim.step()
    assert alu.result.get() == 8
    # Test SHL
    alu.a.set(1)
    alu.b.set(2)
    alu.op.set(5)
    sim.step()
    assert alu.result.get() == 4
    # Test SHR
    alu.a.set(8)
    alu.b.set(1)
    alu.op.set(6)
    sim.step()
    assert alu.result.get() == 4


def test_counter() -> None:
    sim = Simulator()
    counter = Counter(sim, "counter", width=8)
    counter.rst.set(1)
    counter.clk.set(0); sim.step()
    counter.clk.set(1); sim.step()
    assert counter.count.get() == 0
    counter.rst.set(0)
    counter.en.set(1)
    for i in range(5):
        counter.clk.set(0); sim.step()
        counter.clk.set(1); sim.step()
    assert counter.count.get() == 5
    # Test load
    counter.load.set(1)
    counter.data_in.set(100)
    counter.clk.set(0); sim.step()
    counter.clk.set(1); sim.step()
    assert counter.count.get() == 100
    counter.load.set(0)


def test_fsm() -> None:
    sim = Simulator()
    fsm = FSM(sim, "fsm", ["IDLE", "RUN", "DONE", "ERROR"])
    fsm.rst.set(1)
    fsm.clk.set(0); sim.step()
    fsm.clk.set(1); sim.step()
    assert fsm.current_state.get() == 0  # IDLE
    fsm.rst.set(0)
    # Add transition
    fsm.transition("IDLE", "RUN", lambda: True)
    fsm.clk.set(0); sim.step()
    fsm.clk.set(1); sim.step()
    assert fsm.current_state.get() == 1  # RUN
    # Add RUN -> DONE
    fsm.transition("RUN", "DONE", lambda: True)
    fsm.clk.set(0); sim.step()
    fsm.clk.set(1); sim.step()
    assert fsm.current_state.get() == 2  # DONE


def test_register_file() -> None:
    sim = Simulator()
    rf = RegisterFile(sim, "regfile", num_regs=16, width=8)
    rf.wr_en.set(1)
    rf.wr_addr.set(3)
    rf.wr_data.set(0xAA)
    rf.clk.set(0); sim.step()
    rf.clk.set(1); sim.step()
    rf.wr_en.set(0)
    rf.rd_addr1.set(3)
    sim.step()
    assert rf.rd_data1.get() == 0xAA
    # Second read port
    rf.rd_addr2.set(3)
    sim.step()
    assert rf.rd_data2.get() == 0xAA


def test_spec_parsing() -> None:
    module_type, spec = parse_spec("Design an 8-bit ALU with add and sub")
    assert module_type == "alu"
    module_type, spec = parse_spec("Create a 16-bit counter with enable")
    assert module_type == "counter"
    module_type, spec = parse_spec("Make a finite state machine with 4 states")
    assert module_type == "finite state machine"
    module_type, spec = parse_spec("Build a register file with 32 registers")
    assert module_type == "register file"


def test_agents() -> None:
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        log = ExecutionLog(Path(tmp) / "exec.jsonl")

        # Spec agent
        hsa = HardwareSpecificationAgent(log)
        spec = "Design an 8-bit ALU supporting ADD, SUB, AND, OR, XOR"
        parsed = hsa.run(spec)
        assert parsed["module_type"] == "alu"
        assert "width" in parsed["constraints"]

        # RTL design agent
        rda = RTLDesignAgent(log)
        rtl = rda.run(parsed)
        assert rtl["module_name"] == "alu"
        assert "ports" in rtl

        # Testbench agent
        tba = TestbenchGenerationAgent(log)
        tb = tba.run("alu", [{"a": 1, "b": 2, "op": 0, "expected": 3}])
        assert "testbench" in tb

        # Verification agent - test directly without tool serialization
        sim = Simulator()
        alu = ALU(sim, "alu")
        va = VerificationAgent(log)
        vectors = [{"inputs": {"a": 5, "b": 3, "op": 0}, "outputs": {"result": 8}}]
        result = va._tool_verify(alu, vectors)
        assert result["passed"] == 1

        # Debugging agent - test directly
        da = DebuggingAgent(log)
        trace = da._tool_trace(alu, vectors[0])
        assert "trace" in trace
        assert len(trace["trace"]) > 0


if __name__ == "__main__":
    test_logic_value()
    test_alu()
    test_counter()
    test_fsm()
    test_register_file()
    test_spec_parsing()
    test_agents()
    print("All tests passed!")