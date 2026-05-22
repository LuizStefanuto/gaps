"""
Consolidated data fetcher for all instruments.
Reads configuration from config/instruments.yaml
"""
import os
import time
from tvDatafeed import TvDatafeed, Interval
import yfinance as yf
import pandas as pd
from pathlib import Path
import yaml
from typing import Optional


def load_config(config_path: str = "config/instruments.yaml") -> dict:
    """Load configuration from YAML file."""
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def get_interval(timeframe: str) -> Interval:
    """Map timeframe string to tvDatafeed Interval enum."""
    mapping = {
        "1min": Interval.in_1_minute,
        "5min": Interval.in_5_minute,
        "15min": Interval.in_15_minute,
        "30min": Interval.in_30_minute,
        "1hour": Interval.in_1_hour,
        "4hour": Interval.in_4_hour,
        "daily": Interval.in_daily,
        "weekly": Interval.in_weekly,
        "monthly": Interval.in_monthly,
    }
    return mapping.get(timeframe)


def fetch_tradingview(symbol: str, exchange: str, interval: Interval, n_bars: int, tv: TvDatafeed) -> Optional[pd.DataFrame]:
    """Fetch data from TradingView with retry logic."""
    if tv is None:
        return None

    retries = 3
    for attempt in range(retries):
        try:
            df = tv.get_hist(
                symbol=symbol,
                exchange=exchange,
                interval=interval,
                n_bars=n_bars
            )
            if df is not None and not df.empty:
                return df
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(2)
    return None


def fetch_yfinance(symbol: str, interval: str) -> Optional[pd.DataFrame]:
    """Fetch data from yfinance (fallback for certain instruments)."""
    try:
        ticker_map = {
            "SPX": "^GSPC",
        }
        ticker = yf.Ticker(ticker_map.get(symbol, symbol))
        interval_map = {
            "weekly": "1wk",
            "monthly": "1mo",
        }
        df = ticker.history(period="max", interval=interval_map.get(interval, interval))
        if not df.empty:
            df.columns = [col.lower() for col in df.columns]
        return df
    except Exception:
        return None


def fetch_instrument(name: str, config: dict, tv: Optional[TvDatafeed] = None, append: bool = False) -> None:
    """Fetch all timeframes for a single instrument.

    Args:
        name: Instrument name
        config: Configuration dict
        tv: TvDatafeed connection
        append: If True, append new data to existing files instead of skipping
    """
    instr_config = config["instruments"][name]
    symbol = instr_config["symbol"]
    exchange = instr_config["exchange"]
    folder = Path(instr_config["folder"])
    source = instr_config["source"]
    timeframes = instr_config["timeframes"]
    n_bars = config["tradingview"]["n_bars"]
    skip_existing = config["output"]["skip_existing"] and not append
    retries = config["output"]["retries"]

    folder.mkdir(exist_ok=True)

    print(f"Fetching data for {symbol} ({name})...")
    print("-" * 50)

    for tf in timeframes:
        output_path = folder / f"{tf}.parquet"

        # Check if file exists and read existing data for appending
        existing_df = None
        last_timestamp = None
        existing_tz = None

        if output_path.exists():
            if skip_existing:
                print(f"  Skipping {tf} (already exists)")
                continue
            elif append:
                try:
                    existing_df = pd.read_parquet(output_path)
                    existing_df = existing_df.sort_index()
                    last_timestamp = existing_df.index.max()
                    existing_tz = existing_df.index.tz
                    print(f"  Fetching {tf} (existing ends at {last_timestamp})...", end=" ")
                except Exception as e:
                    print(f"  Error reading existing {tf}: {e}")
                    continue
            else:
                print(f"  Fetching {tf} (will overwrite)...", end=" ")
        else:
            print(f"  Fetching {tf}...", end=" ")

        if source == "tradingview":
            interval = get_interval(tf)
            if interval is None:
                print(f"skipped (unsupported timeframe)")
                continue

            df = fetch_tradingview(symbol, exchange, interval, n_bars, tv)

            if df is not None:
                # Normalize timezone
                if df.index.tz is None:
                    df.index = df.index.tz_localize('UTC')
                elif df.index.tz != 'UTC':
                    df.index = df.index.tz_convert('UTC')

                # Merge with existing data if appending
                if existing_df is not None and last_timestamp is not None:
                    # Ensure last_timestamp is in the same timezone as new data (UTC)
                    # New data is already normalized to UTC above
                    if existing_tz is None:
                        # Existing data is naive, treat as UTC
                        last_timestamp = last_timestamp.tz_localize('UTC')
                        # Also normalize existing_df index for concatenation
                        existing_df.index = existing_df.index.tz_localize('UTC')
                    elif existing_tz != 'UTC':
                        # Convert existing timezone to UTC
                        last_timestamp = last_timestamp.tz_convert('UTC')
                        # Also normalize existing_df index for concatenation
                        existing_df.index = existing_df.index.tz_convert('UTC')

                    # Keep only new data (after last timestamp)
                    new_df = df[df.index > last_timestamp]
                    if len(new_df) > 0:
                        df = pd.concat([existing_df, new_df]).sort_index()
                        # Remove duplicates (keep newer data)
                        df = df[~df.index.duplicated(keep='last')]
                        print(f"appended {len(new_df)} new bars ({len(df)} total)")
                    else:
                        print(f"no new data (already up to date)")
                        continue
                else:
                    print(f"saved {len(df)} bars")

                df.to_parquet(output_path)
            else:
                # Fallback to yfinance for weekly/monthly SPX
                if name == "sp500" and tf in ["weekly", "monthly"]:
                    print("fallback to yfinance...", end=" ")
                    df = fetch_yfinance(symbol, tf)
                    if df is not None and not df.empty:
                        # Normalize timezone
                        if df.index.tz is None:
                            df.index = df.index.tz_localize('UTC')
                        elif df.index.tz != 'UTC':
                            df.index = df.index.tz_convert('UTC')

                        # Merge with existing data if appending
                        if existing_df is not None and last_timestamp is not None:
                            # Ensure last_timestamp is in the same timezone as new data (UTC)
                            if existing_tz is None:
                                last_timestamp = last_timestamp.tz_localize('UTC')
                                # Also normalize existing_df index for concatenation
                                existing_df.index = existing_df.index.tz_localize('UTC')
                            elif existing_tz != 'UTC':
                                last_timestamp = last_timestamp.tz_convert('UTC')
                                # Also normalize existing_df index for concatenation
                                existing_df.index = existing_df.index.tz_convert('UTC')

                            new_df = df[df.index > last_timestamp]
                            if len(new_df) > 0:
                                df = pd.concat([existing_df, new_df]).sort_index()
                                df = df[~df.index.duplicated(keep='last')]
                                print(f"appended {len(new_df)} new bars ({len(df)} total)")
                            else:
                                print(f"no new data")
                                continue
                        else:
                            print(f"saved {len(df)} bars")
                        df.to_parquet(output_path)
                    else:
                        print("failed")
                else:
                    print("failed")

    # Generate resampled timeframes (e.g., 10min from 5min)
    resample_timeframes(folder, timeframes, verbose=True)

    print("-" * 50)


def resample_timeframes(folder: Path, timeframes: list[str], verbose: bool = True) -> None:
    """
    Generate resampled timeframes from existing data.

    Currently supports:
    - 10min from 5min

    Args:
        folder: Path to instrument folder
        timeframes: List of configured timeframes
        verbose: Print progress messages
    """
    # Check if we need to generate 10min (if 5min exists and 10min is configured)
    if "5min" in timeframes and "10min" in timeframes:
        input_path = folder / "5min.parquet"
        output_path = folder / "10min.parquet"

        if input_path.exists():
            try:
                df_5min = pd.read_parquet(input_path)
                df_5min = df_5min.sort_index()

                # Get existing 10min data if exists (for append mode)
                existing_df = None
                last_timestamp = None
                if output_path.exists():
                    existing_df = pd.read_parquet(output_path)
                    existing_df = existing_df.sort_index()
                    last_timestamp = existing_df.index.max()

                # Resample to 10min
                df_10min = df_5min.resample("10min").agg({
                    "open": "first",
                    "high": "max",
                    "low": "min",
                    "close": "last",
                    "volume": "sum",
                }).dropna()

                # If existing data, only keep new data
                if existing_df is not None and last_timestamp is not None:
                    new_df = df_10min[df_10min.index > last_timestamp]
                    if len(new_df) > 0:
                        df_10min = pd.concat([existing_df, new_df]).sort_index()
                        df_10min = df_10min[~df_10min.index.duplicated(keep='last')]
                        if verbose:
                            print(f"  Generated 10min from 5min: added {len(new_df)} bars ({len(df_10min)} total)")
                    else:
                        if verbose:
                            print(f"  10min already up to date")
                else:
                    if verbose:
                        print(f"  Generated 10min from 5min: {len(df_10min)} bars")

                df_10min.to_parquet(output_path)
            except Exception as e:
                if verbose:
                    print(f"  Error resampling to 10min: {e}")


def fetch_all(instruments: Optional[list[str]] = None, config_path: str = "config/instruments.yaml", append: bool = False) -> None:
    """
    Fetch data for specified instruments or all configured instruments.

    Args:
        instruments: List of instrument names to fetch (e.g., ['sp500', 'eurusd'])
                     If None, fetches all configured instruments.
        config_path: Path to configuration file
        append: If True, append new data to existing files instead of skipping/overwriting
    """
    config = load_config(config_path)

    # Prefer environment variables so credentials never need to be committed.
    tradingview_config = config.get("tradingview", {})
    username = os.getenv("TRADINGVIEW_USERNAME") or tradingview_config.get("username")
    password = os.getenv("TRADINGVIEW_PASSWORD") or tradingview_config.get("password")

    tv = None
    if username and password:
        tv = TvDatafeed(username, password)
    else:
        print("TradingView credentials not set. TradingView-backed instruments may be skipped.")
        print("Set TRADINGVIEW_USERNAME and TRADINGVIEW_PASSWORD to enable full data fetching.")

    # Determine which instruments to fetch
    if instruments:
        instr_names = instruments
    else:
        instr_names = list(config["instruments"].keys())

    # Fetch each instrument
    for name in instr_names:
        if name not in config["instruments"]:
            print(f"Warning: Instrument '{name}' not found in config")
            continue
        fetch_instrument(name, config, tv, append=append)

    print("Done!")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Fetch market data for trading analysis")
    parser.add_argument(
        "instruments",
        nargs="*",
        help="Instrument names to fetch (default: all)"
    )
    parser.add_argument(
        "--config",
        default="config/instruments.yaml",
        help="Path to config file"
    )
    parser.add_argument(
        "--append",
        action="store_true",
        help="Append new data to existing files instead of skipping them"
    )

    args = parser.parse_args()

    fetch_all(
        instruments=args.instruments if args.instruments else None,
        config_path=args.config,
        append=args.append
    )
