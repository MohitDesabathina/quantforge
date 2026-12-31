# QuantForge

Test a momentum rule on seeded synthetic prices with a walk-forward backtest. The engine chooses a lookback using prior sessions and executes at the next open with explicit fees and slippage.

[Implementation](simulation.py) · [Tests](tests/test_sim.py) · [Architecture](ARCHITECTURE.md) · [Benchmark](BENCHMARK.md)

Synthetic single-asset research lab, local only. No trading or real quotes. Set PYTHON to a Python 3.14.11 executable. Run setup.bat, then run.bat and open the printed local URL. Stop with Ctrl+C. For offline setup copy .runtime/vendor and .runtime/wheels from a verified setup on the same platform and run setup.bat offline. Use verify.bat fast and verify.bat full. Windows Edge is used by probe.py. Run pwsh -File release.ps1 in this repository for a fresh verification package. Mac counterparts sh setup.sh, sh run.sh, sh verify.sh fast and sh verify.sh full are not runtime-verified.

Select pure noise or alternating serial correlation. Choose a seed, 500–5000 daily bars and commission and slippage from 0–100 basis points each. Run backtest, inspect fills and switch to Walk-forward windows. Zero-based bar numbers. The newest 25 distinct runs appear in history. Inputs may be edited without changing displayed results until submitted. A repeated configuration loads its saved run. Local databases stay under .runtime.

HTTP POST /runs requires JSON and X-Lab set to local. Fields are seed, market (noise or regime), bars, fee and slip. GET /runs lists recent configurations. GET /runs/{id} retrieves a saved simulation. For lock errors retry after the writer finishes. For integrity errors preserve the database and sidecars and rebuild from the source in a fresh directory. Rerun saved configurations or restore a verified backup.

## Walk-forward strategy evaluation
Each candidate trains for 250 bars before its test fold, using only prior closes. Account positions carry across test boundaries. Stress paths keep the selected windows and resize whole shares under changed costs. A 512-draw circular bootstrap of 10-bar return blocks reports a conditional distribution and its standard deviation. Compare only matching market, bars, seed and version via /compare?base=ID&candidate=ID. Older results remain readable. This is a synthetic experiment.

## Project history

Some Git dates represent reconstructed portfolio milestones and may differ from actual development dates. [Development notes](STATUS.md) record local checks and limitations.
