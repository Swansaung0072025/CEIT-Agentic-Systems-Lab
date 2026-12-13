"""Tests for Project 04 — Automated Hardware-in-the-Loop Firmware Debugger."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shared.agent_runtime import ExecutionLog  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hardware_sim import (  # noqa: E402
    SimulatedBoard, GPIOBank, UART, SPI, I2C, InterruptController, IRQ_EXTI0
)
from firmware_analysis import FirmwareAnalyzer  # noqa: E402
from agents import (  # noqa: E402
    FirmwareAnalysisAgent,
    DatasheetResearchAgent,
    TestGenerationAgent,
    DebuggingAgent,
    VerificationAgent,
)


def test_gpio_bank() -> None:
    bank = GPIOBank(0x40020000, "GPIOA")
    # Configure pin 5 as output
    bank.set_mode(5, 1)
    bank.pins[5].write(1)
    assert bank.pins[5].level == 1
    # Read IDR (input mode)
    bank.set_mode(3, 0)
    bank.pins[3].level = 1
    idr = bank.read_idr()
    assert idr & (1 << 3)
    # Write ODR
    bank.write_odr(0x20)  # bit 5
    assert bank.pins[5].level == 1


def test_uart() -> None:
    uart = UART(0x40013800, "USART1")
    uart.enable(True)
    uart.enable_tx(True)
    uart.write_dr(0x41)
    assert uart.regs.DR == 0x41
    assert uart.regs.SR & uart.regs.SR_TXE
    assert uart.regs.SR & uart.regs.SR_TC
    # Receive
    uart.inject_rx([0x42, 0x43])
    assert uart.read_dr() == 0x42
    assert uart.read_dr() == 0x43


def test_spi() -> None:
    spi = SPI(0x40013000, "SPI1")
    spi.enable(True)
    spi.inject_rx([0x55])
    spi.write_dr(0xAA)
    assert spi.regs.DR == 0x55  # Received value after transfer


def test_i2c() -> None:
    i2c = I2C(0x40005400, "I2C1")
    i2c.enable(True)
    i2c.start_master_write(0x48)
    assert i2c.regs.SR1 & i2c.regs.SR1_SB
    i2c.write_dr(0x00)
    assert i2c.regs.SR1 & i2c.regs.SR1_TXE


def test_nvic() -> None:
    nvic = InterruptController()
    nvic.enable_irq(IRQ_EXTI0, priority=1)
    nvic.trigger_irq(IRQ_EXTI0)
    assert nvic.is_pending(IRQ_EXTI0)
    nvic.clear_pending(IRQ_EXTI0)
    assert not nvic.is_pending(IRQ_EXTI0)


def test_board_integration() -> None:
    board = SimulatedBoard()
    # Test memory map read/write
    val = board.mem.read32(board.gpio_banks["GPIOA"].base_addr + 0x10)  # IDR
    assert isinstance(val, int)
    # First set pins 0-7 as output via MODER
    board.mem.write32(board.gpio_banks["GPIOA"].base_addr + 0x00, 0x5555)  # pins 0-7 = output (mode 01)
    board.mem.write32(board.gpio_banks["GPIOA"].base_addr + 0x14, 0xFF)  # ODR
    # Verify ODR write propagated
    assert board.gpio_banks["GPIOA"].pins[0].level == 1
    assert board.gpio_banks["GPIOA"].pins[7].level == 1


def test_firmware_analysis_detects_issues() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        src = tmpdir / "src"
        src.mkdir()
        (src / "test.c").write_text("""
void foo(void) {
    GPIOA->ODR = 1;  // Missing volatile
    while (!(SPI1->SR & SPI_SR_TXE));  // No timeout
    strcpy(buf, src);  // Unsafe
    HAL_Delay(100);  // Blocking in ISR context
}
void EXTI0_IRQHandler(void) {
    HAL_Delay(10);  // Blocking in ISR
}
""")
        analyzer = FirmwareAnalyzer(src)
        findings = analyzer.analyze()
        # Should find at least some issues
        categories = {f.category for f in findings}
        assert "register" in categories or "timing" in categories
        severities = {f.severity for f in findings}
        assert "critical" in severities or "high" in severities


def test_agents() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        log = ExecutionLog(tmpdir / "exec.jsonl")

        # Datasheet agent
        da = DatasheetResearchAgent(log)
        reg = da.call_tool("lookup_register", mcu_family="STM32F4", register="GPIOA_MODER")
        assert reg.data["found"]

        # Test gen agent
        src = tmpdir / "src"
        src.mkdir()
        (src / "main.c").write_text("int main(void) { return 0; }")
        tg = TestGenerationAgent(src, log)
        res = tg.run("main")
        assert res.get("generated")

        # Debugging agent
        board = SimulatedBoard()
        dbg = DebuggingAgent(board, log)
        res = dbg.run("step")
        assert res["status"] == "simulated"

        # Verification agent
        va = VerificationAgent(log)
        results = [{"passed": True}, {"passed": True}]
        reqs = ["req1", "req2"]
        vres = va.run(results, reqs)
        assert vres["status"] == "PASS"
        assert vres["passed"] == 2


if __name__ == "__main__":
    test_gpio_bank()
    test_uart()
    test_spi()
    test_i2c()
    test_nvic()
    test_board_integration()
    test_firmware_analysis_detects_issues()
    test_agents()
    print("All tests passed!")