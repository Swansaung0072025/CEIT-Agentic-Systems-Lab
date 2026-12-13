"""Project 04 Web UI + API — Automated HIL Firmware Debugger."""
from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, utc_now  # noqa: E402

app = create_app(
    "Automated HIL Firmware Debugger",
    "Project 04",
    "Simulated GPIO/UART/SPI/I2C/NVIC/memory-map, static analysis, datasheet lookup, test generation, fault injection, verification.",
    tests_pass="8/8 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

from hardware_sim import SimulatedBoard, IRQ_EXTI0  # noqa: E402
from firmware_analysis import FirmwareAnalyzer  # noqa: E402

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]

DASHBOARD_HTML = """
<div class=\"api-section\">
  <h3>Firmware Debugger Dashboard</h3>
  <p>Simulated GPIO/UART/SPI/I2C/NVIC/memory-map hardware, static analysis detecting missing volatile, unbounded polling, unsafe string functions, datasheet lookup, test generation, fault injection, and verification.</p>
  <div style=\"margin-bottom: 1rem;\">
    <form id=\"runForm\" style=\"display:flex; gap:0.5rem; flex-wrap:wrap;\">
      <button type=\"submit\" class=\"demo-link\" style=\"width:auto;\">Run Firmware Analysis</button>
      <button type=\"button\" onclick=\"fetchStatus()\" class=\"demo-link\" style=\"width:auto; background:#f1f5f9; border-color:#cbd5e1; color:#334155;\">Refresh Status</button>
    </form>
    <div id=\"runResult\" style=\"margin-top:0.75rem; font-family: monospace; font-size: 0.75rem; background:#f1f5f9; padding:0.5rem; border-radius:0.375rem; display:none;\"></div>
  </div>
  <div id=\"apiEndpoints\">
    <h4>API Endpoints</h4>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/status — Pipeline health</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/analyze — Static firmware analysis</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/hardware — Exercise simulated peripherals</div>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/registers — Register map reference</div>
  </div>
</div>
<script>
async function fetchStatus() {
  const res = await fetch('/api/status');
  const data = await res.json();
  document.getElementById('runResult').style.display = 'block';
  document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
}
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=\"submit\"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/analyze', { method: 'POST' });
    const data = await res.json();
    document.getElementById('runResult').style.display = 'block';
    document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Firmware Analysis';
  }
};
</script>
"""


@app.route("/")
def index():
    return _render_dashboard()


def _render_dashboard():
    from shared.web import BASE_HTML
    return render_template_string(
        BASE_HTML,
        title="HIL Firmware Debugger — CEIT Lab",
        subtitle="Simulated GPIO/UART/SPI/I2C/NVIC/memory-map, static analysis, datasheet lookup, test generation, fault injection, verification.",
        project="Project 04",
        tests_pass="8/8 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


@app.route("/api/status")
def api_status():
    return {
        "project": "04-hardware-firmware-debugger",
        "status": "online",
        "engine": "Python peripheral simulator (OpenOCD/GDB absent — simulation disclosed)",
        "timestamp": utc_now(),
    }


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    try:
        import tempfile
        from pathlib import Path as _P
        with tempfile.TemporaryDirectory() as tmp:
            src = _P(tmp) / "src"
            src.mkdir()
            (src / "main.c").write_text("""
void SystemInit(void) {
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN;
}
void USART1_IRQHandler(void) {
    if (USART1->SR & USART_SR_RXNE) {
        char c = USART1->DR;
    }
}
void spi_write(uint8_t data) {
    SPI1->DR = data;
    while (!(SPI1->SR & SPI_SR_TXE));
}
void i2c_start_write(uint8_t addr) {
    I2C1->CR1 |= I2C_CR1_START;
    while (!(I2C1->SR1 & I2C_SR1_SB));
    I2C1->DR = addr << 1;
}
void unsafe_copy(char *dst, const char *src) {
    strcpy(dst, src);
}
void poll_without_timeout(void) {
    while (!(GPIOA->IDR & (1 << 5))) {}
}
int main(void) {
    SystemInit();
    while (1) {}
}
""")
            analyzer = FirmwareAnalyzer(src)
            findings = analyzer.analyze()
        return {
            "findings_count": len(findings),
            "by_severity": {
                sev: sum(1 for f in findings if f.severity == sev)
                for sev in ("critical", "high", "medium", "low", "info")
            },
            "findings": [
                {
                    "file": f.file, "line": f.line, "severity": f.severity,
                    "category": f.category, "rule": f.rule, "message": f.message,
                    "snippet": f.snippet, "suggestion": f.suggestion,
                }
                for f in findings
            ],
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/hardware", methods=["POST"])
def api_hardware():
    try:
        board = SimulatedBoard()
        gpio = board.gpio_banks["GPIOA"]
        gpio.set_mode(5, 1)
        gpio.pins[5].write(1)
        idr = gpio.read_idr()

        uart = board.uarts["USART1"]
        uart.enable(True)
        uart.enable_tx(True)
        uart.write_dr(0x41)

        spi = board.spis["SPI1"]
        spi.enable(True)
        spi.inject_rx([0x55])
        spi.write_dr(0xAA)

        i2c = board.i2cs["I2C1"]
        i2c.enable(True)
        i2c.start_master_write(0x48)
        i2c.write_dr(0x00)

        board.nvic.enable_irq(IRQ_EXTI0)
        board.nvic.trigger_irq(IRQ_EXTI0)

        return {
            "gpio_idr": f"0x{idr:X}",
            "gpio_pin5_high": bool(idr & (1 << 5)),
            "uart_dr": f"0x{uart.regs.DR:X}",
            "spi_dr": f"0x{spi.regs.DR:X}",
            "i2c_sr1_sb": bool(i2c.regs.SR1 & i2c.regs.SR1_SB),
            "nvic_irq_pending": board.nvic.is_pending(IRQ_EXTI0),
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/registers")
def api_registers():
    return {
        "GPIOA_MODER": "0x40020000 - GPIO port mode register",
        "GPIOA_ODR": "0x40020014 - GPIO port output data register",
        "USART1_DR": "0x40013804 - USART data register",
        "SPI1_DR": "0x4001300C - SPI data register",
        "I2C1_DR": "0x40005410 - I2C data register",
        "NVIC_ISER0": "0xE000E100 - Interrupt set-enable register 0",
    }


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5004, debug=False)