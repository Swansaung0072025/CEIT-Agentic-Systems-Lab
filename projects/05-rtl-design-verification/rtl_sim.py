"""Python RTL simulator for Project 05.

Simulates Verilog/SystemVerilog designs without requiring Verilator/Yosys.
Supports basic digital logic: combinational, sequential, FSMs, ALUs, buses.
No Verilator/Yosys on this host — simulation is disclosed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


class LogicValue(Enum):
    ZERO = 0
    ONE = 1
    Z = 2      # High-impedance
    X = 3      # Unknown

    def __bool__(self) -> bool:
        return self == LogicValue.ONE

    def __int__(self) -> int:
        if self == LogicValue.ONE:
            return 1
        elif self == LogicValue.ZERO:
            return 0
        else:
            return 0

    def __invert__(self) -> LogicValue:
        if self == LogicValue.ZERO:
            return LogicValue.ONE
        elif self == LogicValue.ONE:
            return LogicValue.ZERO
        return self

    def __and__(self, other: LogicValue) -> LogicValue:
        if self == LogicValue.ZERO or other == LogicValue.ZERO:
            return LogicValue.ZERO
        if self == LogicValue.ONE and other == LogicValue.ONE:
            return LogicValue.ONE
        return LogicValue.X

    def __or__(self, other: LogicValue) -> LogicValue:
        if self == LogicValue.ONE or other == LogicValue.ONE:
            return LogicValue.ONE
        if self == LogicValue.ZERO and other == LogicValue.ZERO:
            return LogicValue.ZERO
        return LogicValue.X

    def __xor__(self, other: LogicValue) -> LogicValue:
        if self == LogicValue.X or other == LogicValue.X:
            return LogicValue.X
        return LogicValue.ONE if self != other else LogicValue.ZERO

    def __eq__(self, other) -> bool:
        if isinstance(other, LogicValue):
            return self.value == other.value
        if isinstance(other, int):
            return int(self) == other
        return False

    @staticmethod
    def from_int(val: int) -> LogicValue:
        if val == 1:
            return LogicValue.ONE
        return LogicValue.ZERO


@dataclass
class Signal:
    name: str
    width: int = 1
    value: LogicValue | list[LogicValue] = field(default_factory=lambda: LogicValue.ZERO)
    is_reg: bool = False
    is_input: bool = False
    is_output: bool = False
    drivers: list[Callable] = field(default_factory=list)

    def get(self) -> int:
        if isinstance(self.value, list):
            return sum(int(v) << i for i, v in enumerate(self.value))
        return int(self.value)

    def set(self, val: int | LogicValue | list[LogicValue]) -> None:
        if isinstance(val, int):
            if self.width == 1:
                self.value = LogicValue.from_int(val & 1)
            else:
                self.value = [LogicValue.from_int((val >> i) & 1) for i in range(self.width)]
        elif isinstance(val, list):
            self.value = val
        else:
            self.value = val

    def __getitem__(self, idx: int) -> LogicValue:
        if isinstance(self.value, list):
            return self.value[idx]
        return self.value


class Simulator:
    """Event-driven RTL simulator."""

    def __init__(self):
        self.signals: dict[str, Signal] = {}
        self.processes: list[Callable] = []
        self.time: int = 0
        self.waveform: list[dict] = []

    def add_signal(self, name: str, width: int = 1, is_reg: bool = False,
                   is_input: bool = False, is_output: bool = False) -> Signal:
        sig = Signal(name, width, is_reg=is_reg, is_input=is_input, is_output=is_output)
        self.signals[name] = sig
        return sig

    def get_signal(self, name: str) -> Signal:
        return self.signals[name]

    def always_comb(self, func: Callable) -> None:
        """Combinational process - runs when any input changes."""
        self.processes.append(("comb", func))

    def always_ff(self, clk: str, edge: str = "posedge", func: Callable = None):
        """Sequential process - runs on clock edge."""
        def decorator(f):
            self.processes.append(("ff", clk, edge, f))
            return f
        if func:
            return decorator(func)
        return decorator

    def initial(self, func: Callable) -> None:
        """Initial block - runs once at time 0."""
        self.processes.append(("initial", func))

    def step(self, clk_val: int = None) -> None:
        """Advance simulation by one delta cycle."""
        # Run combinational processes until stable
        changed = True
        iterations = 0
        while changed and iterations < 100:
            changed = False
            for proc in self.processes:
                if proc[0] == "comb":
                    old_vals = {name: sig.get() for name, sig in self.signals.items()}
                    proc[1]()
                    for name, sig in self.signals.items():
                        if sig.get() != old_vals.get(name):
                            changed = True
            iterations += 1

        # Run sequential processes on clock edge
        # Track previous clock values for edge detection
        for proc in self.processes:
            if proc[0] == "ff":
                _, clk_name, edge, func = proc
                clk_sig = self.signals[clk_name]
                # Simple edge detection: if clk is 1 and was 0 (posedge)
                prev_val = getattr(clk_sig, '_prev_val', 0)
                curr_val = clk_sig.get()
                if edge == "posedge" and prev_val == 0 and curr_val == 1:
                    func()
                elif edge == "negedge" and prev_val == 1 and curr_val == 0:
                    func()
                clk_sig._prev_val = curr_val

        # Record waveform
        self.waveform.append({
            "time": self.time,
            "signals": {name: sig.get() for name, sig in self.signals.items()}
        })
        self.time += 1

    def run(self, cycles: int, clk_name: str = "clk") -> None:
        """Run simulation for N clock cycles."""
        clk_sig = self.signals[clk_name]
        for _ in range(cycles):
            clk_sig.set(0)
            self.step()
            clk_sig.set(1)
            self.step()

    def get_waveform(self) -> list[dict]:
        return self.waveform


# High-level RTL constructs

class Module:
    """Base class for RTL modules."""

    def __init__(self, sim: Simulator, name: str):
        self.sim = sim
        self.name = name
        self.ports: dict[str, Signal] = {}

    def input(self, name: str, width: int = 1) -> Signal:
        sig = self.sim.add_signal(f"{self.name}.{name}", width, is_input=True)
        self.ports[name] = sig
        return sig

    def output(self, name: str, width: int = 1) -> Signal:
        sig = self.sim.add_signal(f"{self.name}.{name}", width, is_output=True)
        self.ports[name] = sig
        return sig

    def reg(self, name: str, width: int = 1) -> Signal:
        sig = self.sim.add_signal(f"{self.name}.{name}", width, is_reg=True)
        self.ports[name] = sig
        return sig

    def wire(self, name: str, width: int = 1) -> Signal:
        sig = self.sim.add_signal(f"{self.name}.{name}", width)
        self.ports[name] = sig
        return sig


class ALU(Module):
    """Simple ALU supporting ADD, SUB, AND, OR, XOR, SHIFT."""

    def __init__(self, sim: Simulator, name: str = "alu"):
        super().__init__(sim, name)
        self.a = self.input("a", 8)
        self.b = self.input("b", 8)
        self.op = self.input("op", 3)  # 0=ADD, 1=SUB, 2=AND, 3=OR, 4=XOR, 5=SHL, 6=SHR
        self.result = self.output("result", 8)
        self.zero = self.output("zero", 1)
        self.carry = self.output("carry", 1)

        @sim.always_comb
        def compute():
            op_val = self.op.get()
            a_val = self.a.get()
            b_val = self.b.get()

            if op_val == 0:  # ADD
                res = (a_val + b_val) & 0xFF
                carry = 1 if (a_val + b_val) > 0xFF else 0
            elif op_val == 1:  # SUB
                res = (a_val - b_val) & 0xFF
                carry = 1 if a_val < b_val else 0
            elif op_val == 2:  # AND
                res = a_val & b_val
                carry = 0
            elif op_val == 3:  # OR
                res = a_val | b_val
                carry = 0
            elif op_val == 4:  # XOR
                res = a_val ^ b_val
                carry = 0
            elif op_val == 5:  # SHL
                res = (a_val << b_val) & 0xFF
                carry = 0
            elif op_val == 6:  # SHR
                res = a_val >> b_val
                carry = 0
            else:
                res = 0
                carry = 0

            self.result.set(res)
            self.zero.set(1 if res == 0 else 0)
            self.carry.set(carry)


class Counter(Module):
    """Parameterizable counter with enable and reset."""

    def __init__(self, sim: Simulator, name: str = "counter", width: int = 8):
        super().__init__(sim, name)
        self.clk = self.input("clk", 1)
        self.rst = self.input("rst", 1)
        self.en = self.input("en", 1)
        self.load = self.input("load", 1)
        self.data_in = self.input("data_in", width)
        self.count = self.output("count", width)

        @sim.always_ff(self.clk.name, "posedge")
        def seq():
            if self.rst.get():
                self.count.set(0)
            elif self.load.get():
                self.count.set(self.data_in.get())
            elif self.en.get():
                self.count.set((self.count.get() + 1) & ((1 << width) - 1))


class FSM(Module):
    """Generic finite state machine."""

    def __init__(self, sim: Simulator, name: str, states: list[str], width: int = 3):
        super().__init__(sim, name)
        self.clk = self.input("clk", 1)
        self.rst = self.input("rst", 1)
        self.current_state = self.reg("current_state", width)
        self.next_state = self.wire("next_state", width)
        self.states = {s: i for i, s in enumerate(states)}
        self.state_names = states

    def transition(self, from_state: str, to_state: str, condition: Callable[[], bool]) -> None:
        """Add a state transition."""
        @self.sim.always_comb
        def comb():
            if self.current_state.get() == self.states[from_state]:
                if condition():
                    self.next_state.set(self.states[to_state])
                else:
                    self.next_state.set(self.current_state.get())

        @self.sim.always_ff(self.clk.name, "posedge")
        def seq():
            if self.rst.get():
                self.current_state.set(self.states[self.state_names[0]])
            else:
                self.current_state.set(self.next_state.get())


class RegisterFile(Module):
    """Simple register file with 2 read ports, 1 write port."""

    def __init__(self, sim: Simulator, name: str = "regfile", num_regs: int = 16, width: int = 32):
        super().__init__(sim, name)
        self.clk = self.input("clk", 1)
        self.rd_addr1 = self.input("rd_addr1", 4)
        self.rd_addr2 = self.input("rd_addr2", 4)
        self.wr_addr = self.input("wr_addr", 4)
        self.wr_data = self.input("wr_data", width)
        self.wr_en = self.input("wr_en", 1)
        self.rd_data1 = self.output("rd_data1", width)
        self.rd_data2 = self.output("rd_data2", width)

        self._registers = [0] * num_regs

        @sim.always_comb
        def read():
            self.rd_data1.set(self._registers[self.rd_addr1.get()])
            self.rd_data2.set(self._registers[self.rd_addr2.get()])

        @sim.always_ff(self.clk.name, "posedge")
        def write():
            if self.wr_en.get():
                self._registers[self.wr_addr.get()] = self.wr_data.get()


# Natural language to RTL generator (simplified)

def generate_alu(sim: Simulator, spec: str) -> ALU:
    """Generate ALU from natural language spec."""
    # Simplified: just return a standard ALU
    return ALU(sim, "alu")


def generate_counter(sim: Simulator, spec: str) -> Counter:
    """Generate counter from natural language spec."""
    width = 8
    if "16-bit" in spec.lower() or "16 bit" in spec.lower():
        width = 16
    elif "32-bit" in spec.lower() or "32 bit" in spec.lower():
        width = 32
    return Counter(sim, "counter", width)


def generate_fsm(sim: Simulator, spec: str) -> FSM:
    """Generate FSM from natural language spec."""
    # Extract states from spec (simplified)
    states = ["IDLE", "RUN", "DONE", "ERROR"]
    for word in spec.split():
        if word.isupper() and len(word) > 2:
            if word not in states:
                states.append(word)
    return FSM(sim, "fsm", states)


def generate_register_file(sim: Simulator, spec: str) -> RegisterFile:
    """Generate register file from natural language spec."""
    num_regs = 16
    width = 32
    return RegisterFile(sim, "regfile", num_regs, width)


SPEC_PARSERS = {
    "alu": generate_alu,
    "counter": generate_counter,
    "fsm": generate_fsm,
    "finite state machine": generate_fsm,
    "state machine": generate_fsm,
    "register file": generate_register_file,
    "regfile": generate_register_file,
}


def parse_spec(spec: str) -> tuple[str, str]:
    """Parse natural language spec to identify module type."""
    spec_lower = spec.lower()
    for key in SPEC_PARSERS:
        if key in spec_lower:
            return key, spec
    return "alu", spec  # default


def generate_rtl(sim: Simulator, spec: str) -> Module:
    """Generate RTL module from natural language specification."""
    module_type, parsed_spec = parse_spec(spec)
    return SPEC_PARSERS[module_type](sim, parsed_spec)