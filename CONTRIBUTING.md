# Contributing

1. Each project under `projects/` is independent: its README, tests, and demo must stand alone.
2. No fabricated results: telemetry, benchmarks, security findings, and test outcomes must come from real execution. Simulated parts are labeled.
3. No committed secrets: `.env` is gitignored; credentials come from environment variables.
4. Add a test for every new behavior; run `python -m pytest` from the project root before marking work complete.
5. Update `docs/STATUS.md` when a project's PASS/PARTIAL/BLOCKED classification changes.