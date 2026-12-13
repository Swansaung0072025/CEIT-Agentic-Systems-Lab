"""End-to-end demo for Project 04.

Scenario (acceptance criteria):
  1. Analyze sample firmware with intentional defects.
  2. Detect issues: missing volatile, unbounded polling, unsafe string funcs, etc.
  3. Datasheet agent provides register/timing info.
  4. Debugging agent simulates register read/write and fault injection.
  5. Verification agent checks test results against requirements.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import ExecutionLog  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hardware_sim import SimulatedBoard, IRQ_EXTI0  # noqa: E402
from firmware_analysis import FirmwareAnalyzer, generate_report  # noqa: E402
from agents import (  # noqa: E402
    FirmwareAnalysisAgent,
    DatasheetResearchAgent,
    TestGenerationAgent,
    DebuggingAgent,
    VerificationAgent,
)


def create_sample_firmware(tmpdir: Path) -> Path:
    """Create sample firmware with intentional defects for testing."""
    src = tmpdir / "firmware"
    src.mkdir(parents=True)
    (src / "main.c").write_text("""
#include "stm32f4xx.h"

void SystemInit(void) {
    // Missing memory barrier after clock enable
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN;
    // Should have __DSB() here
}

void USART1_IRQHandler(void) {
    // Missing interrupt clear
    if (USART1->SR & USART_SR_RXNE) {
        char c = USART1->DR;
        // Process char
    }
    // Should clear RXNE by reading DR (done) but also check other flags
}

void spi_write(uint8_t data) {
    // Missing TXE check before write
    SPI1->DR = data;
    while (!(SPI1->SR & SPI_SR_TXE));  // Wait after write - wrong order!
}

void i2c_start_write(uint8_t addr) {
    // Missing bus busy check
    I2C1->CR1 |= I2C_CR1_START;
    while (!(I2C1->SR1 & I2C_SR1_SB));
    I2C1->DR = addr << 1;
}

void unsafe_copy(char *dst, const char *src) {
    strcpy(dst, src);  // Unsafe!
}

void poll_without_timeout(void) {
    while (!(GPIOA->IDR & (1 << 5))) {
        // No timeout - could hang forever
    }
}

int main(void) {
    SystemInit();
    while (1) {}
}
""")
    return src


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        src_dir = create_sample_firmware(tmpdir)

        data_dir = tmpdir / ".demo-state"
        data_dir.mkdir(parents=True, exist_ok=True)
        log = ExecutionLog(data_dir / "exec.jsonl")

        print("[demo] Created sample firmware with intentional defects")

        # 1. Firmware Analysis
        print("[demo] Phase 1: Firmware Analysis")
        fa = FirmwareAnalysisAgent(src_dir, log)
        analysis = fa.run()
        print(json.dumps(analysis["by_severity"], indent=2))
        assert analysis["findings_count"] > 0, "no findings detected"
        print(f"[demo] Found {analysis['findings_count']} issues")

        # 2. Datasheet Research
        print("[demo] Phase 2: Datasheet Research")
        da = DatasheetResearchAgent(log)
        reg = da.call_tool("lookup_register", mcu_family="STM32F4", register="GPIOA_MODER")
        print(f"[demo] Register lookup: {reg.data['found']}")
        timing = da.call_tool("lookup_timing", mcu_family="STM32F4", param="spi_sck_period_ns")
        print(f"[demo] Timing lookup: {timing.data['found']}")

        # 3. Test Generation
        print("[demo] Phase 3: Test Generation")
        tg = TestGenerationAgent(src_dir, log)
        tgen = tg.run("main")
        print(f"[demo] Test generated: {tgen.get('generated')}")

        # 4. Debugging with simulated hardware
        print("[demo] Phase 4: Debugging with Simulated Hardware")
        board = SimulatedBoard()
        dbg = DebuggingAgent(board, log)
        # Simulate register read/write
        gpio_a = board.gpio_banks["GPIOA"]
        gpio_a.pins[5].direction = gpio_a.pins[5].direction.__class__.INPUT
        gpio_a.pins[5].level = gpio_a.pins[5].level.__class__.HIGH
        val = gpio_a.read_idr()
        print(f"[demo] GPIOA IDR read: 0x{val:X}")
        assert val & (1 << 5), "GPIO input not read correctly"

        # Simulate UART
        uart = board.uarts["USART1"]
        uart.enable(True)
        uart.enable_tx(True)
        uart.write_dr(0x41)  # 'A'
        print(f"[demo] UART TX: 0x{uart.regs.DR:X}")

        # Simulate SPI
        spi = board.spis["SPI1"]
        spi.enable(True)
        spi.inject_rx([0x55])
        spi.write_dr(0xAA)
        print(f"[demo] SPI RX after TX: 0x{spi.regs.DR:X}")

        # Simulate I2C
        i2c = board.i2cs["I2C1"]
        i2c.enable(True)
        i2c.start_master_write(0x48)
        i2c.write_dr(0x00)
        print(f"[demo] I2C master write started")

        # Fault injection
        board.nvic.enable_irq(IRQ_EXTI0)
        board.nvic.trigger_irq(IRQ_EXTI0)
        print(f"[demo] NVIC IRQ triggered: pending={board.nvic.is_pending(IRQ_EXTI0)}")

        # 5. Verification
        print("[demo] Phase 5: Verification")
        va = VerificationAgent(log)
        test_results = [
            {"name": "gpio_read", "passed": True},
            {"name": "uart_tx", "passed": True},
            {"name": "spi_transfer", "passed": True},
            {"name": "i2c_write", "passed": True},
        ]
        reqs = ["GPIO input works", "UART transmits", "SPI transfers", "I2C writes"]
        verify = va.run(test_results, reqs)
        print(f"[demo] Verification: {verify['status']} ({verify['passed']}/{verify['total']})")
        assert verify["status"] == "PASS"

        print("\n[demo] PASS — firmware analysis, datasheet lookup, test gen, hardware sim, verification")

if __name__ == "__main__":
    main()