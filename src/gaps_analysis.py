"""
Gap detection and fill analysis module.

This module provides functions to:
1. Detect price gaps (up and down)
2. Track when gaps are filled
3. Analyze extreme moves before fills
"""
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Optional, Tuple


def detect_gaps(df: pd.DataFrame) -> pd.DataFrame:
    """
    Detect price gaps in OHLCV data.

    A gap occurs when:
    - Down gap: previous low > next high (price opens below previous low)
    - Up gap: previous high < next low (price opens above previous high)

    Args:
        df: DataFrame with OHLCV columns (open, high, low, close, volume)

    Returns:
        DataFrame with added gap columns:
        - gap: 'up', 'down', or None
        - gap_size: size of the gap in price units
        - fill_level: price level that would fill the gap
    """
    df = df.copy()

    # Normalize timezone to UTC for consistent merging across data sources
    if df.index.tz is None:
        df.index = df.index.tz_localize('UTC')
    elif df.index.tz != 'UTC':
        df.index = df.index.tz_convert('UTC')

    # Gap detection
    prev_low = df["low"].shift(1)
    prev_high = df["high"].shift(1)
    next_high = df["high"].shift(-1)
    next_low = df["low"].shift(-1)

    df["gap"] = np.select(
        [prev_low > next_high, prev_high < next_low],
        ["down", "up"],
        default=None
    )

    # Calculate gap size
    df["gap_size"] = np.nan
    down_mask = df["gap"] == "down"
    df.loc[down_mask, "gap_size"] = prev_low - next_high

    up_mask = df["gap"] == "up"
    df.loc[up_mask, "gap_size"] = next_low - prev_high

    # Set fill level (the previous high/low that needs to be reached)
    df["fill_level"] = np.select(
        [df["gap"].eq("up"), df["gap"].eq("down")],
        [df["high"].shift(1), df["low"].shift(1)],
        default=np.nan
    )

    return df


def find_fill_times(df: pd.DataFrame) -> pd.DataFrame:
    """
    Find when gaps are filled (when price reaches the fill level).

    Args:
        df: DataFrame with gap and fill_level columns (from detect_gaps)

    Returns:
        DataFrame with added columns:
        - filled@: timestamp when gap was filled
        - fill_duration: time from gap to fill
    """
    df = df.copy()
    # Initialize filled@ - use Series with correct dtype for timezone-aware data
    if df.index.tz is not None:
        df["filled@"] = pd.Series(dtype=f'datetime64[ns, {df.index.tz}]', index=df.index)
    else:
        df["filled@"] = pd.NaT

    # Down gaps: filled when high reaches fill_level
    down_gaps = df.index[df["gap"] == "down"]
    for t0 in down_gaps:
        level = df.at[t0, "fill_level"]
        future = df.loc[t0:].iloc[1:]
        hit = future.index[future["high"].ge(level)]
        if len(hit) > 0:
            df.at[t0, "filled@"] = hit[0]

    # Up gaps: filled when low reaches fill_level
    up_gaps = df.index[df["gap"] == "up"]
    for t0 in up_gaps:
        level = df.at[t0, "fill_level"]
        future = df.loc[t0:].iloc[1:]
        hit = future.index[future["low"].le(level)]
        if len(hit) > 0:
            df.at[t0, "filled@"] = hit[0]

    df["fill_duration"] = df["filled@"] - df.index

    return df


def analyze_extremes(df: pd.DataFrame) -> pd.DataFrame:
    """
    Analyze extreme price moves between gap occurrence and fill.

    For down gaps: finds the lowest price before fill
    For up gaps: finds the highest price before fill

    Args:
        df: DataFrame with gap, filled@, and fill_level columns

    Returns:
        DataFrame with added columns:
        - extreme_to_fill: extreme price level reached
        - extreme_time: when extreme was reached
        - extreme_duration: time from gap to extreme
        - extreme_drawdown: drawdown from gap to extreme
    """
    df = df.copy()
    df["extreme_to_fill"] = np.nan
    # Initialize extreme_time - use Series with correct dtype for timezone-aware data
    if df.index.tz is not None:
        df["extreme_time"] = pd.Series(dtype=f'datetime64[ns, {df.index.tz}]', index=df.index)
    else:
        df["extreme_time"] = pd.NaT

    down_mask = df["gap"] == "down"
    up_mask = df["gap"] == "up"

    # Down gaps: find lowest point before fill
    filled_down = df[(df["gap"] == "down") & df["filled@"].notna()]
    for t0, t_fill in zip(filled_down.index, filled_down["filled@"]):
        period = df.loc[t0:t_fill]
        df.at[t0, "extreme_to_fill"] = period["low"].min()
        df.at[t0, "extreme_time"] = period["low"].idxmin()

    # Up gaps: find highest point before fill
    filled_up = df[(df["gap"] == "up") & df["filled@"].notna()]
    for t0, t_fill in zip(filled_up.index, filled_up["filled@"]):
        period = df.loc[t0:t_fill]
        df.at[t0, "extreme_to_fill"] = period["high"].max()
        df.at[t0, "extreme_time"] = period["high"].idxmax()

    df["extreme_duration"] = df["extreme_time"] - df.index

    # Calculate drawdown (how much price moved against the gap before filling)
    df["extreme_drawdown"] = np.nan
    df.loc[down_mask, "extreme_drawdown"] = (
        df.loc[down_mask, "fill_level"] - df.loc[down_mask, "extreme_to_fill"]
    )
    df.loc[up_mask, "extreme_drawdown"] = (
        df.loc[up_mask, "extreme_to_fill"] - df.loc[up_mask, "fill_level"]
    )

    return df


def run_gap_analysis(
    input_path: Path,
    output_path: Optional[Path] = None,
    verbose: bool = True
) -> Tuple[pd.DataFrame, dict]:
    """
    Run complete gap analysis pipeline on a single timeframe file.

    Pipeline:
    1. Detect gaps
    2. Find fill times
    3. Analyze extremes
    4. Save results

    Args:
        input_path: Path to input parquet file (from data/raw/)
        output_path: Path to save output (default: data/processed/ with '_gaps_analysis' suffix)
        verbose: Print progress messages

    Returns:
        Tuple of (analyzed DataFrame, summary dict with gap stats)
    """
    if output_path is None:
        # Convert data/raw/instrument/tf.parquet -> data/processed/instrument/tf_gaps_analysis.parquet
        parts = input_path.parts
        # Find 'raw' index and replace with 'processed'
        if 'raw' in parts:
            idx = parts.index('raw')
            parts = parts[:idx] + ('processed',) + parts[idx+1:]
        output_path = Path(*parts).with_stem(input_path.stem + '_gaps_analysis')

    if verbose:
        print(f"  Processing {input_path.name}...", end=" ")

    # Read and sort
    df = pd.read_parquet(input_path)
    df = df.sort_index()

    # Run pipeline
    df = detect_gaps(df)
    df = find_fill_times(df)
    df = analyze_extremes(df)

    # Ensure output folder exists
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Save
    df.to_parquet(output_path, index=True)

    # Summary stats
    gap_count = len(df[df['gap'].notna()])
    fill_count = len(df[df['filled@'].notna()])
    summary = {
        "gap_count": gap_count,
        "fill_count": fill_count,
        "fill_rate": fill_count / gap_count * 100 if gap_count > 0 else 0,
    }

    if verbose:
        print(f"done ({gap_count} gaps, {fill_count} filled, {summary['fill_rate']:.1f}% filled)")

    return df, summary


def analyze_instrument(
    instrument: str,
    raw_folder: Optional[Path] = None,
    timeframes: Optional[list[str]] = None,
    verbose: bool = True
) -> dict:
    """
    Run gap analysis for all timeframes of an instrument.

    Args:
        instrument: Instrument name (e.g., 'sp500', 'eurusd')
        raw_folder: Path to raw data folder (default: data/raw/instrument_name)
        timeframes: List of timeframes to analyze (default: all *.parquet files)
        verbose: Print progress messages

    Returns:
        Dict mapping timeframe to summary stats
    """
    if raw_folder is None:
        raw_folder = Path(f"data/raw/{instrument}")

    # Find all timeframe files
    if timeframes is None:
        timeframes = sorted([
            f.stem for f in raw_folder.glob("*.parquet")
            if not f.stem.endswith("_gaps_analysis")
        ])

    results = {}

    if verbose:
        print(f"\n{instrument.upper()}")
        print("-" * 50)

    for tf in timeframes:
        input_path = raw_folder / f"{tf}.parquet"

        if not input_path.exists():
            if verbose:
                print(f"  {tf}: skipped (not found)")
            continue

        try:
            df, summary = run_gap_analysis(input_path, verbose=verbose)
            results[tf] = summary
        except Exception as e:
            if verbose:
                print(f"  {tf}: error - {e}")
            results[tf] = {"error": str(e)}

    return results


def analyze_all(
    instruments: list[str],
    timeframes: Optional[list[str]] = None,
    raw_base_folder: Path = Path("data/raw"),
    verbose: bool = True
) -> dict:
    """
    Run gap analysis for multiple instruments.

    Args:
        instruments: List of instrument names
        timeframes: List of timeframes to analyze per instrument
        raw_base_folder: Base path containing raw instrument folders (default: data/raw/)
        verbose: Print progress messages

    Returns:
        Nested dict: {instrument: {timeframe: summary_stats}}
    """
    all_results = {}

    for inst in instruments:
        raw_folder = raw_base_folder / inst
        if not raw_folder.exists():
            if verbose:
                print(f"Warning: {inst} folder not found at {raw_folder}")
            continue

        results = analyze_instrument(inst, raw_folder, timeframes, verbose)
        all_results[inst] = results

    if verbose:
        print("\nDone!")

    return all_results
