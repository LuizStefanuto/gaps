"""
Run gap analysis on instrument data.

Usage:
    python run_gaps_analysis.py              # Analyze all instruments
    python run_gaps_analysis.py sp500        # Analyze specific instrument
    python run_gaps_analysis.py sp500 eurusd  # Analyze multiple instruments
"""
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.gaps_analysis import analyze_all

# Default instruments to analyze
DEFAULT_INSTRUMENTS = ["sp500", "eurusd", "win_fut", "wdo_fut", "mrve3"]


def main(instruments=None, timeframes=None):
    """
    Run gap analysis for specified instruments.

    Args:
        instruments: List of instrument names (default: all)
        timeframes: List of timeframes (default: all found)
    """
    if instruments is None:
        instruments = DEFAULT_INSTRUMENTS

    print("=" * 50)
    print("GAP ANALYSIS")
    print("=" * 50)

    results = analyze_all(
        instruments=instruments,
        timeframes=timeframes,
        raw_base_folder=Path("data/raw"),
        verbose=True
    )

    # Print summary
    print("\n" + "=" * 50)
    print("SUMMARY")
    print("=" * 50)

    for inst, tf_results in results.items():
        total_gaps = sum(r.get("gap_count", 0) for r in tf_results.values())
        total_fills = sum(r.get("fill_count", 0) for r in tf_results.values())
        fill_rate = total_fills / total_gaps * 100 if total_gaps > 0 else 0

        print(f"{inst.upper()}: {total_gaps} gaps, {total_fills} filled ({fill_rate:.1f}%)")


if __name__ == "__main__":
    instruments = sys.argv[1:] if len(sys.argv) > 1 else None
    main(instruments)
