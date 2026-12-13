"""Simulated hardware interfaces for Project 04.

Provides virtual GPIO, UART, SPI, I2C, interrupts, and memory-mapped registers.
No physical hardware or OpenOCD/GDB on this host — simulation is disclosed.
"""
from __future__ import annotations

import random
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any


class GPIODirection(IntEnum):
    INPUT = 0
    OUTPUT = 1


class GPIOLevel(IntEnum):
    LOW = 0
    HIGH = 1


@dataclass
class GPIOPin:
    pin: int
    direction: GPIODirection = GPIODirection.INPUT
    level: GPIOLevel = GPIOLevel.LOW
    pull_up: bool = False
    pull_down: bool = False
    interrupt_enabled: bool = False
    interrupt_trigger: str = "none"  # "rising", "falling", "both", "none"
    interrupt_pending: bool = False

    def read(self) -> int:
        return self.level

    def write(self, level: int) -> None:
        if self.direction == GPIODirection.OUTPUT:
            old = self.level
            self.level = GPIOLevel(level)
            # Check for interrupt trigger
            if self.interrupt_enabled:
                if self.interrupt_trigger == "rising" and old == 0 and level == 1:
                    self.interrupt_pending = True
                elif self.interrupt_trigger == "falling" and old == 1 and level == 0:
                    self.interrupt_pending = True
                elif self.interrupt_trigger == "both" and old != level:
                    self.interrupt_pending = True


class GPIOBank:
    """Simulates a 32-pin GPIO bank (like STM32 GPIOA)."""

    def __init__(self, base_addr: int = 0x40020000, name: str = "GPIOA"):
        self.base_addr = base_addr
        self.name = name
        self.pins: dict[int, GPIOPin] = {i: GPIOPin(i) for i in range(32)}
        self._lock = threading.Lock()

    def get_pin(self, pin: int) -> GPIOPin:
        with self._lock:
            return self.pins.get(pin, GPIOPin(pin))

    def read_idr(self) -> int:
        """Read Input Data Register (IDR)."""
        with self._lock:
            val = 0
            for i, pin in self.pins.items():
                if pin.direction == GPIODirection.INPUT:
                    val |= (pin.level << i)
            return val

    def write_odr(self, val: int) -> None:
        """Write Output Data Register (ODR)."""
        with self._lock:
            for i in range(16):
                if val & (1 << i):
                    self.pins[i].write(1)
                else:
                    self.pins[i].write(0)

    def set_mode(self, pin: int, mode: int) -> None:
        """Set pin mode: 0=input, 1=output, 2=alt func, 3=analog."""
        with self._lock:
            if mode == 0:
                self.pins[pin].direction = GPIODirection.INPUT
            elif mode == 1:
                self.pins[pin].direction = GPIODirection.OUTPUT

    def configure_interrupt(self, pin: int, trigger: str, enable: bool) -> None:
        with self._lock:
            self.pins[pin].interrupt_enabled = enable
            self.pins[pin].interrupt_trigger = trigger


@dataclass
class UARTRegisters:
    """Simulated UART registers (STM32-like)."""
    SR: int = 0xC0  # TXE=1, TC=1 (ready to transmit)
    DR: int = 0
    BRR: int = 0x1D4C  # Default baud rate divisor
    CR1: int = 0
    CR2: int = 0
    CR3: int = 0
    GTPR: int = 0

    # Status register bits
    SR_PE = 1 << 0   # Parity error
    SR_FE = 1 << 1   # Framing error
    SR_NE = 1 << 2   # Noise error
    SR_ORE = 1 << 3  # Overrun error
    SR_IDLE = 1 << 4 # IDLE line detected
    SR_RXNE = 1 << 5 # Read data register not empty
    SR_TC = 1 << 6   # Transmission complete
    SR_TXE = 1 << 7  # Transmit data register empty
    SR_LBD = 1 << 8  # LIN break detection
    SR_CTS = 1 << 9  # CTS flag


class UART:
    """Simulated UART peripheral."""

    def __init__(self, base_addr: int = 0x40013800, name: str = "USART1"):
        self.base_addr = base_addr
        self.name = name
        self.regs = UARTRegisters()
        self.rx_buffer: list[int] = []
        self.tx_buffer: list[int] = []
        self._lock = threading.Lock()
        self._callback = None

    def write_dr(self, val: int) -> None:
        """Write to data register (transmit)."""
        with self._lock:
            self.regs.DR = val & 0xFF
            self.tx_buffer.append(self.regs.DR)
            self.regs.SR &= ~UARTRegisters.SR_TXE  # Clear TXE
            # Simulate immediate transmission complete
            self.regs.SR |= UARTRegisters.SR_TC | UARTRegisters.SR_TXE
            if self._callback:
                self._callback(self.regs.DR)

    def read_dr(self) -> int:
        """Read from data register (receive)."""
        with self._lock:
            self.regs.SR &= ~UARTRegisters.SR_RXNE
            if self.rx_buffer:
                return self.rx_buffer.pop(0)
            return 0

    def inject_rx(self, data: list[int]) -> None:
        """Inject received bytes (simulate external device sending)."""
        with self._lock:
            self.rx_buffer.extend(data)
            self.regs.SR |= UARTRegisters.SR_RXNE

    def set_baud_rate(self, brr: int) -> None:
        with self._lock:
            self.regs.BRR = brr

    def enable(self, enable: bool) -> None:
        with self._lock:
            if enable:
                self.regs.CR1 |= 1 << 13  # UE bit
                self.regs.SR |= UARTRegisters.SR_TXE | UARTRegisters.SR_TC
            else:
                self.regs.CR1 &= ~(1 << 13)

    def enable_rx(self, enable: bool) -> None:
        with self._lock:
            if enable:
                self.regs.CR1 |= 1 << 2  # RE bit
            else:
                self.regs.CR1 &= ~(1 << 2)

    def enable_tx(self, enable: bool) -> None:
        with self._lock:
            if enable:
                self.regs.CR1 |= 1 << 3  # TE bit
            else:
                self.regs.CR1 &= ~(1 << 3)

    def on_tx(self, callback) -> None:
        self._callback = callback


@dataclass
class SPIRegisters:
    CR1: int = 0
    CR2: int = 0
    SR: int = 0x02  # TXE=1
    DR: int = 0
    CRCPR: int = 0x07
    RXCRCR: int = 0
    TXCRCR: int = 0
    I2SCFGR: int = 0
    I2SPR: int = 0

    # Status register bits
    SR_RXNE = 1 << 0
    SR_TXE = 1 << 1
    SR_CHSIDE = 1 << 2
    SR_UDR = 1 << 3
    SR_CRCERR = 1 << 4
    SR_MODF = 1 << 5
    SR_OVR = 1 << 6
    SR_BSY = 1 << 7
    SR_FRE = 1 << 8


class SPI:
    """Simulated SPI peripheral."""

    def __init__(self, base_addr: int = 0x40013000, name: str = "SPI1"):
        self.base_addr = base_addr
        self.name = name
        self.regs = SPIRegisters()
        self.rx_buffer: list[int] = []
        self.tx_buffer: list[int] = []
        self._lock = threading.Lock()
        self._mode = 0  # CPOL, CPHA
        self._cs_active = False

    def write_dr(self, val: int) -> None:
        with self._lock:
            self.regs.DR = val & 0xFF
            self.tx_buffer.append(self.regs.DR)
            self.regs.SR &= ~SPIRegisters.SR_TXE
            # Simulate immediate response
            if self.rx_buffer:
                self.regs.DR = self.rx_buffer.pop(0)
                self.regs.SR |= SPIRegisters.SR_RXNE
            self.regs.SR |= SPIRegisters.SR_TXE

    def read_dr(self) -> int:
        with self._lock:
            self.regs.SR &= ~SPIRegisters.SR_RXNE
            if self.rx_buffer:
                return self.rx_buffer.pop(0)
            return 0

    def inject_rx(self, data: list[int]) -> None:
        with self._lock:
            self.rx_buffer.extend(data)
            self.regs.SR |= SPIRegisters.SR_RXNE

    def set_mode(self, mode: int) -> None:
        with self._lock:
            self._mode = mode
            self.regs.CR1 = (self.regs.CR1 & ~0x03) | (mode & 0x03)

    def enable(self, enable: bool) -> None:
        with self._lock:
            if enable:
                self.regs.CR1 |= 1 << 6  # SPE bit
            else:
                self.regs.CR1 &= ~(1 << 6)


@dataclass
class I2CRegisters:
    CR1: int = 0
    CR2: int = 0
    OAR1: int = 0
    OAR2: int = 0
    DR: int = 0
    SR1: int = 0
    SR2: int = 0
    CCR: int = 0
    TRISE: int = 0

    # SR1 bits
    SR1_SB = 1 << 0      # Start bit
    SR1_ADDR = 1 << 1    # Address sent/matched
    SR1_BTF = 1 << 2     # Byte transfer finished
    SR1_ADD10 = 1 << 3   # 10-bit header sent
    SR1_STOPF = 1 << 4   # Stop detection
    SR1_RXNE = 1 << 6    # Data register not empty (receiver)
    SR1_TXE = 1 << 7     # Data register empty (transmitter)
    SR1_BERR = 1 << 8    # Bus error
    SR1_ARLO = 1 << 9    # Arbitration lost
    SR1_AF = 1 << 10     # Acknowledge failure
    SR1_OVR = 1 << 11    # Overrun/Underrun
    SR1_PECERR = 1 << 12 # PEC Error
    SR1_TIMEOUT = 1 << 14
    SR1_SMBALERT = 1 << 15


class I2C:
    """Simulated I2C peripheral."""

    def __init__(self, base_addr: int = 0x40005400, name: str = "I2C1"):
        self.base_addr = base_addr
        self.name = name
        self.regs = I2CRegisters()
        self.rx_buffer: list[int] = []
        self.tx_buffer: list[int] = []
        self._lock = threading.Lock()
        self._addr = 0
        self._master_mode = False

    def write_dr(self, val: int) -> None:
        with self._lock:
            self.regs.DR = val & 0xFF
            self.tx_buffer.append(self.regs.DR)
            self.regs.SR1 &= ~I2CRegisters.SR1_TXE
            # Simulate ACK
            self.regs.SR1 |= I2CRegisters.SR1_TXE

    def read_dr(self) -> int:
        with self._lock:
            self.regs.SR1 &= ~I2CRegisters.SR1_RXNE
            if self.rx_buffer:
                return self.rx_buffer.pop(0)
            return 0

    def inject_rx(self, data: list[int]) -> None:
        with self._lock:
            self.rx_buffer.extend(data)
            self.regs.SR1 |= I2CRegisters.SR1_RXNE

    def start_master_write(self, addr: int) -> None:
        with self._lock:
            self._addr = addr
            self._master_mode = True
            self.regs.SR1 |= I2CRegisters.SR1_SB

    def enable(self, enable: bool) -> None:
        with self._lock:
            if enable:
                self.regs.CR1 |= 1 << 0  # PE bit
            else:
                self.regs.CR1 &= ~(1 << 0)


class InterruptController:
    """Simulated NVIC-like interrupt controller."""

    def __init__(self):
        self.enabled: set[int] = set()
        self.pending: set[int] = set()
        self.priority: dict[int, int] = {}
        self._lock = threading.Lock()
        self._handlers: dict[int, list] = defaultdict(list)

    def enable_irq(self, irq: int, priority: int = 0) -> None:
        with self._lock:
            self.enabled.add(irq)
            self.priority[irq] = priority

    def disable_irq(self, irq: int) -> None:
        with self._lock:
            self.enabled.discard(irq)

    def set_pending(self, irq: int) -> None:
        with self._lock:
            self.pending.add(irq)

    def clear_pending(self, irq: int) -> None:
        with self._lock:
            self.pending.discard(irq)

    def is_pending(self, irq: int) -> bool:
        with self._lock:
            return irq in self.pending

    def register_handler(self, irq: int, handler) -> None:
        with self._lock:
            self._handlers[irq].append(handler)

    def trigger_irq(self, irq: int) -> None:
        with self._lock:
            if irq in self.enabled:
                self.pending.add(irq)
                for handler in self._handlers[irq]:
                    try:
                        handler()
                    except Exception:
                        pass


class MemoryMap:
    """Simulated memory-mapped register space."""

    def __init__(self):
        self.regions: dict[int, dict] = {}  # base_addr -> {size, name, handler}
        self._lock = threading.Lock()

    def register_region(self, base: int, size: int, name: str, handler) -> None:
        with self._lock:
            self.regions[base] = {"size": size, "name": name, "handler": handler}

    def read32(self, addr: int) -> int:
        with self._lock:
            for base, info in self.regions.items():
                if base <= addr < base + info["size"]:
                    return info["handler"].read(addr - base)
        return 0

    def write32(self, addr: int, val: int) -> None:
        with self._lock:
            for base, info in self.regions.items():
                if base <= addr < base + info["size"]:
                    info["handler"].write(addr - base, val)
                    return
            # Unmapped write - ignore or log


# Predefined interrupt numbers (STM32-like)
IRQ_EXTI0 = 6
IRQ_EXTI1 = 7
IRQ_EXTI2 = 8
IRQ_EXTI3 = 9
IRQ_EXTI4 = 10
IRQ_EXTI9_5 = 23
IRQ_EXTI15_10 = 40
IRQ_USART1 = 37
IRQ_SPI1 = 35
IRQ_I2C1_EV = 31
IRQ_I2C1_ER = 32


class SimulatedBoard:
    """Complete simulated development board."""

    def __init__(self, name: str = "STM32F4-Discovery"):
        self.name = name
        self.gpio_banks = {
            "GPIOA": GPIOBank(0x40020000, "GPIOA"),
            "GPIOB": GPIOBank(0x40020400, "GPIOB"),
            "GPIOC": GPIOBank(0x40020800, "GPIOC"),
            "GPIOD": GPIOBank(0x40020C00, "GPIOD"),
        }
        self.uarts = {
            "USART1": UART(0x40013800, "USART1"),
            "USART2": UART(0x40004400, "USART2"),
        }
        self.spis = {
            "SPI1": SPI(0x40013000, "SPI1"),
            "SPI2": SPI(0x40003800, "SPI2"),
        }
        self.i2cs = {
            "I2C1": I2C(0x40005400, "I2C1"),
            "I2C2": I2C(0x40005800, "I2C2"),
        }
        self.nvic = InterruptController()
        self.mem = MemoryMap()
        self._setup_memory_map()

    def _setup_memory_map(self) -> None:
        # Register GPIO banks
        for name, bank in self.gpio_banks.items():
            self.mem.register_region(bank.base_addr, 0x400, name, self._gpio_handler(bank))
        # Register UARTs
        for name, uart in self.uarts.items():
            self.mem.register_region(uart.base_addr, 0x400, name, self._uart_handler(uart))
        # Register SPIs
        for name, spi in self.spis.items():
            self.mem.register_region(spi.base_addr, 0x400, name, self._spi_handler(spi))
        # Register I2Cs
        for name, i2c in self.i2cs.items():
            self.mem.register_region(i2c.base_addr, 0x400, name, self._i2c_handler(i2c))

    def _gpio_handler(self, bank):
        class Handler:
            def read(self, offset):
                if offset == 0x10:  # IDR
                    return bank.read_idr()
                return 0
            def write(self, offset, val):
                if offset == 0x14:  # ODR
                    bank.write_odr(val)
                elif offset == 0x00:  # MODER (simplified)
                    for i in range(16):
                        mode = (val >> (i * 2)) & 0x3
                        bank.set_mode(i, mode)
        return Handler()

    def _uart_handler(self, uart):
        class Handler:
            def read(self, offset):
                if offset == 0x00:  # SR
                    return uart.regs.SR
                elif offset == 0x04:  # DR
                    return uart.read_dr()
                elif offset == 0x08:  # BRR
                    return uart.regs.BRR
                elif offset == 0x0C:  # CR1
                    return uart.regs.CR1
                return 0
            def write(self, offset, val):
                if offset == 0x04:  # DR
                    uart.write_dr(val)
                elif offset == 0x08:  # BRR
                    uart.set_baud_rate(val)
                elif offset == 0x0C:  # CR1
                    uart.regs.CR1 = val
        return Handler()

    def _spi_handler(self, spi):
        class Handler:
            def read(self, offset):
                if offset == 0x08:  # SR
                    return spi.regs.SR
                elif offset == 0x0C:  # DR
                    return spi.read_dr()
                elif offset == 0x00:  # CR1
                    return spi.regs.CR1
                return 0
            def write(self, offset, val):
                if offset == 0x0C:  # DR
                    spi.write_dr(val)
                elif offset == 0x00:  # CR1
                    spi.regs.CR1 = val
        return Handler()

    def _i2c_handler(self, i2c):
        class Handler:
            def read(self, offset):
                if offset == 0x14:  # SR1
                    return i2c.regs.SR1
                elif offset == 0x10:  # DR
                    return i2c.read_dr()
                return 0
            def write(self, offset, val):
                if offset == 0x10:  # DR
                    i2c.write_dr(val)
                elif offset == 0x00:  # CR1
                    i2c.regs.CR1 = val
        return Handler()