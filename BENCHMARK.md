# Noise and latency

Windows 11, i5-12500T, Python 3.14.11. verify.bat full tests 200 fixed seeds 0–199, 1,000 bars each, no transaction costs, daily pure noise. 680 out-of-sample sessions. Arithmetic mean cumulative return 2.657%, approximate 95% interval across seeds −0.986% to 6.299%. Zero lies within the interval. This cannot prove absence of an edge. New runs generate `.runtime/noise.json`. Its `observations` rows contain seed, net return and elapsed nanoseconds. The historical `evidence/noise.json` is absent from the checkout. Serial uncached backtest p50 16.466 ms, p95 27.061 ms, p99 29.381 ms (NumPy linear interpolation), including generation and trial metrics, excluding disk and HTTP. One sample per seed.

After setup, run `verify.bat full` in Command Prompt from the project root. `test_noise` uses all 200 calls with no separate warm-up. It computes the interval as the mean plus or minus 1.96 sample standard errors and asserts that it contains zero.
