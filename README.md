# Gap Analysis ECDF

Market gap analysis workflow for multi-timeframe OHLCV data, with gap detection, fill tracking, adverse-move analysis, and ECDF reporting.

## What This Project Does

This project studies price gaps across instruments and timeframes, then measures how those gaps behave after they appear.

It covers:

- detection of `up` and `down` gaps
- calculation of gap size and fill level
- time-to-fill measurement
- extreme move tracking before a gap is filled
- ECDF reports for gap size, fill duration, extreme duration, and extreme drawdown

The purpose is to turn raw gap events into interpretable distributions that can be compared across markets and horizons.

## Why It Is Useful

Many gap-based discussions stop at "the gap filled" or "the gap stayed open." This workflow goes further by measuring:

- how large gaps tend to be
- how long fills tend to take
- how much price can move against the gap before a fill happens
- how these behaviors differ by instrument and timeframe

That makes the project closer to a statistical event study than a chart-only trading idea.

## Repository Structure

- `src/gaps_analysis.py`: reusable analysis functions for detection, fill timing, and extreme-move measurement
- `scripts/fetch_data.py`: multi-instrument data fetcher using TradingView and yfinance
- `scripts/run_gaps_analysis.py`: batch runner for gap analysis across instruments and timeframes
- `scripts/generate_ecdf_reports.py`: ECDF report generator
- `config/instruments.example.yaml`: safe example instrument config
- `outputs/regular/`: sample ECDF HTML reports
- `outputs/exploratory/`: exploratory PDF output

## Sample Outputs

- [S&P 500 ECDF report](outputs/regular/sp500_ecdf.html)
- [EURUSD ECDF report](outputs/regular/eurusd_ecdf.html)
- [WIN futures ECDF report](outputs/regular/win_fut_ecdf.html)
- [Correlation study PDF](outputs/exploratory/gap_analysis_correlation_study.pdf)

## Core Method

### 1. Gap detection

The project uses adjacent-candle comparisons:

- `down` gap: previous low is above the next high
- `up` gap: previous high is below the next low

For each detected gap, it records:

- gap direction
- gap size
- fill level

### 2. Fill tracking

For each gap, the analysis scans forward until price reaches the fill level:

- `down` gaps are filled when future highs reach the fill level
- `up` gaps are filled when future lows reach the fill level

This produces:

- fill timestamp
- fill duration

### 3. Extreme analysis

Before a filled gap closes, the project measures the strongest move against the gap:

- lowest low before fill for `down` gaps
- highest high before fill for `up` gaps

This produces:

- extreme price before fill
- time of the extreme
- duration to the extreme
- extreme drawdown

### 4. ECDF reporting

The project generates HTML reports with percentile markers for:

- gap size
- fill duration
- extreme duration
- extreme drawdown

The ECDF view is useful because it shows the whole distribution, not just averages.

## How To Run

Install dependencies:

```powershell
pip install -r requirements.txt
```

Create a local config file from the example:

```powershell
Copy-Item config/instruments.example.yaml config/instruments.yaml
```

If you want to fetch TradingView-backed data, set credentials in your environment:

```powershell
$env:TRADINGVIEW_USERNAME="your_email"
$env:TRADINGVIEW_PASSWORD="your_password"
```

Fetch data:

```powershell
python scripts/fetch_data.py sp500 eurusd win_fut
```

Run the gap analysis:

```powershell
python scripts/run_gaps_analysis.py sp500 eurusd win_fut
```

Generate ECDF reports:

```powershell
python scripts/generate_ecdf_reports.py sp500 eurusd win_fut
```

## Notes

- The repository includes sample outputs but does not include the raw or processed datasets used to generate them.
- `config/instruments.yaml` is intentionally ignored so credentials and machine-specific paths do not get committed.
- TradingView credentials are optional; the script prefers environment variables when available.
