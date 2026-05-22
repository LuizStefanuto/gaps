"""
Generate ECDF (Empirical Cumulative Distribution Function) charts for gap analysis.

Shows distribution of gap size, fill duration, extreme duration, and extreme drawdown
with percentile markers (50%, 90%, 95%, 99%).

Usage:
    python generate_ecdf_reports.py                  # All instruments
    python generate_ecdf_reports.py sp500            # Specific instrument
    python generate_ecdf_reports.py sp500 eurusd     # Multiple instruments
"""
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from pathlib import Path
import sys
from datetime import datetime

# Default instruments to analyze
DEFAULT_INSTRUMENTS = ["sp500", "eurusd", "win_fut", "wdo_fut", "mrve3"]

# Timeframes to analyze
TIMEFRAMES = [
    "1min_gaps_analysis.parquet",
    "5min_gaps_analysis.parquet",
    "10min_gaps_analysis.parquet",
    "15min_gaps_analysis.parquet",
    "30min_gaps_analysis.parquet",
    "1hour_gaps_analysis.parquet",
    "4hour_gaps_analysis.parquet",
    "daily_gaps_analysis.parquet",
    "weekly_gaps_analysis.parquet",
    "monthly_gaps_analysis.parquet"
]

# Percentiles to mark on charts
PERCENTILES = [0.5, 0.9, 0.95, 0.99]

# Paths
PROCESSED_DIR = Path("data/processed")
OUTPUTS_DIR = Path("outputs/regular")


def generate_ecdf(instrument: str, date: str = None) -> None:
    """
    Generate ECDF charts for a single instrument.

    Args:
        instrument: Instrument name (e.g., 'sp500', 'eurusd')
        date: Date string for filename (default: today's date in YYYY-MM-DD format)
    """
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")

    processed_folder = PROCESSED_DIR / instrument
    output_file = OUTPUTS_DIR / f"{instrument}_ecdf_{date}.html"

    if not processed_folder.exists():
        print(f"Warning: {instrument} processed folder not found at {processed_folder}")
        return

    print(f"\n{instrument.upper()}")
    print("-" * 50)

    # Initialize HTML file
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(f"<html><head><meta charset='utf-8'><title>{instrument.upper()} - ECDF Analysis</title></head><body>\n")
        f.write(f"<h1>{instrument.upper()} - ECDF Analysis</h1>\n")

    # Process each timeframe
    for i_tf, tf_file in enumerate(TIMEFRAMES):
        input_path = processed_folder / tf_file

        if not input_path.exists():
            continue

        print(f"  Processing {tf_file}...", end=" ")

        try:
            df = pd.read_parquet(input_path)
        except Exception as e:
            print(f"error: {e}")
            continue

        fig = make_subplots(
            rows=2,
            cols=2,
            subplot_titles=[
                'Gap Size',
                'Fill Duration (hours)',
                'Extreme Duration (hours)',
                'Extreme Drawdown'
            ]
        )

        cols = ['gap_size', 'fill_duration', 'extreme_duration', 'extreme_drawdown']
        has_data = False

        for i, col in enumerate(cols):
            if col not in df.columns:
                continue

            s = df[col].dropna()
            if s.empty:
                continue

            has_data = True

            # Convert timedelta to hours if needed
            if s.dtype == 'timedelta64[ns]':
                x = s.dt.total_seconds() / 3600
            else:
                x = s

            x = np.sort(x)
            y = np.arange(1, len(x) + 1) / len(x)

            r, c = divmod(i, 2)
            r += 1
            c += 1

            # ECDF line
            fig.add_trace(
                go.Scatter(x=x, y=y, mode='lines', showlegend=False),
                row=r, col=c
            )

            # Percentile markers
            for p in PERCENTILES:
                xp = np.quantile(x, p)

                # Vertical line to percentile
                fig.add_trace(
                    go.Scatter(
                        x=[xp, xp],
                        y=[0, p],
                        mode='lines',
                        line=dict(dash='dot'),
                        showlegend=False
                    ),
                    row=r, col=c
                )

                # Percentile label
                fig.add_trace(
                    go.Scatter(
                        x=[xp],
                        y=[p],
                        mode='markers+text',
                        text=[f'{int(p*100)}%'],
                        textposition='top right',
                        marker=dict(size=7),
                        showlegend=False
                    ),
                    row=r, col=c
                )

        if not has_data:
            print("no data")
            continue

        fig.update_layout(
            title=f"ECDF with Percentile Markers — {tf_file.replace('_gaps_analysis.parquet', '')}",
            height=700
        )

        # Generate HTML (only include plotly.js CDN for first chart)
        html = fig.to_html(
            full_html=False,
            include_plotlyjs="cdn" if i_tf == 0 else False
        )

        # Append to output file
        with open(output_file, "a", encoding="utf-8") as f:
            f.write(f"<h2>{tf_file.replace('_gaps_analysis.parquet', '')}</h2>\n")
            f.write(html)
            f.write("<hr>\n")

        print("done")

    # Close HTML
    with open(output_file, "a", encoding="utf-8") as f:
        f.write("</body></html>")

    print(f"Saved to {output_file}")


def main(instruments=None):
    """
    Generate ECDF charts for specified instruments.

    Args:
        instruments: List of instrument names (default: all)
    """
    if instruments is None:
        instruments = DEFAULT_INSTRUMENTS

    # Ensure outputs directory exists
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 50)
    print("ECDF ANALYSIS")
    print("=" * 50)

    for inst in instruments:
        generate_ecdf(inst)

    print("\n" + "=" * 50)
    print("DONE")
    print("=" * 50)


if __name__ == "__main__":
    instruments = sys.argv[1:] if len(sys.argv) > 1 else None
    main(instruments)
