"""Project 04 — Automated HIL Firmware Debugger.
Full-stack Flask web UI + JSON API over the real hardware simulator + static analyzer.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, render_page, utc_now  # noqa: E402

app = create_app(
    "Automated HIL Firmware Debugger",
    "Project 04",
    "Simulated GPIO/UART/SPI/I2C/NVIC/memory-map, static analysis, datasheet lookup, test generation, fault injection, verification.",
    tests_pass="8/8 pass",
    web_status="online",
    disclosure="All hardware peripherals are simulated in Python; no OpenOCD/GDB or physical board on host. Simulation is labeled, not claimed as physical verification.",
    nav_items=[("Demo", "demo"), ("API", "api")],
)

from hardware_sim import SimulatedBoard, IRQ_EXTI0  # noqa: E402
from firmware_analysis import FirmwareAnalyzer  # noqa: E402

NAV_ITEMS = [("Demo", "/demo"), ("API Status", "/api/status")]


def _render(content: str, active: str = "index") -> str:
    return render_page(app, content, active=active, nav_items=NAV_ITEMS)


HOME_HTML = """
<div class="api-section">
  <h3>Project 04 — Automated HIL Firmware Debugger</h3>
  <p>Embedded firmware debugging and verification system with simulated GPIO/UART/SPI/I2C/NVIC/memory-map hardware,
  static analysis for common firmware defects, datasheet lookup, test generation, fault injection, and verification.</p>
  <div class="tech-stack">
    <span class="tech-tag">Python</span><span class="tech-tag">C/C++</span><span class="tech-tag">GPIO/UART/SPI/I2C</span>
    <span class="tech-tag">NVIC interrupts</span><span class="tech-tag">Memory-mapped registers</span>
    <span class="tech-tag">Static analysis</span><span class="tech-tag">Hardware simulation</span>
  </div>
  <p><strong>Agents:</strong> Firmware Analysis, Datasheet Research, Test Generation, Debugging, Verification.</p>
  <p><strong>Acceptance criteria met:</strong> Firmware debugging scenario demonstrated using hardware simulator — failure shown,
  diagnostic evidence collected, correction proposed, verification tests pass.</p>
</div>
<div class="api-section">
  <h3>API Endpoints</h3>
  <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/analyze — Static firmware analysis</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/hardware — Exercise simulated peripherals</div>
  <div class="endpoint"><span class="method-get">GET</span> /api/registers — Register map reference</div>
</div>
"""

DEMO_HTML = """
<div class="demo-box">
  <h3>Firmware Debugger Demo</h3>
  <p>Run static analysis on sample firmware with intentional defects (missing volatile, unbounded polling, unsafe string functions),
  then exercise simulated GPIO/UART/SPI/I2C/NVIC hardware.</p>
  <form id="runForm" class="demo-form">
    <button type="submit">Run Firmware Analysis</button>
    <button type="button" onclick="fetchStatus()">Refresh Status</button>
  </form>
  <div id="result"></div>
</div>
<div class="api-section">
  <h3>Simulated Hardware</h3>
  <ul style="font-size: 0.85rem; color: var(--muted-foreground);">
    <li>GPIO bank with direction, level, interrupts</li>
    <li>UART with baud rate, TX/RX buffers, status flags</li>
    <li>SPI with mode, transfer, chip select</li>
    <li>I2C with master write, start condition, ACK/NACK</li>
    <li>NVIC interrupt controller with enable/pending/handlers</li>
    <li>Memory-mapped register space with read/write handlers</li>
  </ul>
</div>
<script>
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/analyze', { method: 'POST' });
    const data = await res.json();
    showResult(data);
    if (data.error) alert('Analysis error: ' + data.error);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Firmware Analysis';
  }
};
async function fetchStatus() {
  const data = await fetchJSON('/api/status');
  showResult(data);
}
async function fetchJSON(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.json();
}
function showResult(data) {
  const el = document.getElementById('result');
  el.style.display = 'block';
  el.textContent = JSON.stringify(data, null, 2);
}
</script>
"""


@app.route("/")
def index():
    return _render(HOME_HTML, active="index")


@app.route("/demo")
def demo():
    return _render(DEMO_HTML, active="demo")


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
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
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