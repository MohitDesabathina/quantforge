# Noise and latency

Windows 11, i5-12500T, Python 3.14.11. verify.bat full tests 200 fixed seeds 0–199, 1,000 bars each, no transaction costs, daily pure noise. 680 out-of-sample sessions. Arithmetic mean cumulative return 2.657%, approximate 95% interval across seeds −0.986% to 6.299%. Zero lies within the interval. This cannot prove absence of an edge. New runs generate `.runtime/noise.json`. Its `observations` rows contain seed, net return and elapsed nanoseconds. The historical `evidence/noise.json` is absent from the checkout. Serial uncached backtest p50 16.466 ms, p95 27.061 ms, p99 29.381 ms (NumPy linear interpolation), including generation and trial metrics, excluding disk and HTTP. One sample per seed.

After setup, run `verify.bat full` in Command Prompt from the project root. `test_noise` uses all 200 calls with no separate warm-up. It computes the interval as the mean plus or minus 1.96 sample standard errors and asserts that it contains zero.

## Independent local run on December 31, 2026

The [new sample](docs/noise.json) comes from the same project harness on a shared Intel Core i5-12500T workstation with 16 GB RAM and Windows build 26300. This run used CPython 3.12.14, NumPy 2.3.5 and Pydantic 2.14.3. The release uses a different Python environment. The 200 seeds gave a mean return of 2.657% and an approximate 95% interval from −0.986% to 6.299%. The latency percentiles were 24.1094, 60.8717 and 87.9300 ms using the same interpolation as above. Treat timings from different environments as separate observations.
