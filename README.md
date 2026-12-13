# CEIT Agentic Systems Laboratory

A unified engineering portfolio of **10 independent, runnable computer engineering and information technology systems**, each integrating AI-agent reasoning with deterministic engineering logic. Built per the [CEIT Agentic Systems Lab master spec](composer-pastes/) — real implementations, real tests, simulated or physical limits disclosed honestly.

> CEIT = Computer Engineering and Information Technology: hardware/embedded, networking, software, distributed systems.

## Repository layout

```
CEIT-Agentic-Systems-Lab/
├── README.md                 # this file
├── .env.example              # copy to .env, fill in values
├── CONTRIBUTING.md
├── pyproject.toml            # shared Python metadata
├── shared/                   # reusable foundation (agents, models, telemetry, events, logging, config)
├── projects/                 # 10 independent projects
│   ├── 01-infrastructure-incident-agent/
│   ├── 02-network-intrusion-honeypot/
│   ├── 03-edge-iot-predictive-maintenance/
│   ├── 04-hardware-firmware-debugger/
│   ├── 05-rtl-design-verification/
│   ├── 06-database-query-optimizer/
│   ├── 07-security-testing-patching/
│   ├── 08-distributed-chaos-lab/       # Raft KV store + chaos engineering (PASS — verified)
│   ├── 09-local-first-voice-document-os/
│   └── 10-compiler-performance-tuner/
├── apps/                     # portfolio dashboard (planned, not built yet)
├── docs/                     # architecture, decisions, setup, demonstrations
├── tests/                    # cross-project checks
├── scripts/                  # launch / shutdown helpers
└── data/                     # runtime state (logs, telemetry, demo outputs) — gitignored
```

## Technology constraints (this machine)

| Resource | Status | How the portfolio adapts |
|---|---|---|
| Python 3.15, Node 24, git | Present | Primary implementation languages |
| C/C++ compiler (gcc/clang/cl) | **Absent** | Project 10 cannot natively compile C/C++; fallback = static flag analysis + documented blocker |
| Docker | **Absent** | All projects run natively; Docker Compose documented as optional |
| PostgreSQL | **Absent** | Project 6 uses SQLite as a shadow DB with PostgreSQL-compatible SQL, limitation disclosed |
| Verilator / Yosys / OpenOCD | **Absent** | Projects 4 & 5 use Python hardware/RTL simulators; physical toolchain = optional adapter |
| Ollama | Installed (not on PATH) | Optional local model provider; `CEIT_MODEL_PROVIDER=fallback` runs fully offline |
| RAM 8 GB / disk 32 GB free | Constrained | Projects run one at a time; small datasets; no heavy local models |

Every project is independently runnable and independently testable. Nothing requires running all ten at once.

## Status

See `docs/STATUS.md` for the per-project PASS / PARTIAL / BLOCKED classification against the master spec's acceptance criteria.

## Running a project demo

Each project folder has its own `README.md` with setup and a `demo.py` (or equivalent) that runs its acceptance scenario end to end:

```powershell
# Example (Project 08, Distributed Consensus & Chaos Lab)
cd C:\Users\NYAN SWAN SAUNG\CEIT-Agentic-Systems-Lab\projects\08-distributed-chaos-lab
python demo.py
```

Tests per project live in `projects/<n>-*/tests/` and run with `python -m pytest`.

## Principles (non-negotiable, from the master spec)

- Deterministic engineering performs the work; agents reason, diagnose, coordinate — they never fabricate telemetry, benchmarks, or test results.
- No hardcoded or committed API keys; credentials come from environment variables only.
- Simulated components are labeled `SIMULATED`; physical integration claims are never made without physical hardware.
- A system that cannot be verified in this environment is classified `PARTIAL` or `BLOCKED` with the exact blocker documented — never misclassified as `PASS`.

## License

Internal engineering portfolio. No license implied.