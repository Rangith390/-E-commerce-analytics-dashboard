"""Phase 2: Data Understanding.

Read-only inspection of all raw CSV datasets in `data/raw/` using Pandas
and NumPy. This script does not modify, clean, or filter any source files.
"""

from pathlib import Path
import numpy as np
import pandas as pd

# Keywords commonly used in date or timestamp column names
DATE_NAME_KEYWORDS = (
    "date",
    "time",
    "timestamp",
    "dt",
    "created",
    "updated",
    "approved",
    "delivered",
    "estimated",
    "purchased",
    "shipping_limit",
)


def get_raw_data_dir() -> Path:
    """Return the relative path to `data/raw` from the project root."""
    if "__file__" in globals():
        # Script lives at <project_root>/notebooks/01_data_understanding.py
        project_root = Path(__file__).resolve().parent.parent
        return project_root / "data" / "raw"

    # Fallback when executed interactively in an editor or notebook session
    cwd = Path(".")
    candidate = cwd / "data" / "raw"
    return candidate if candidate.exists() else cwd.parent / "data" / "raw"


def identify_date_columns(df: pd.DataFrame) -> list[str]:
    """Identify date- or timestamp-related columns without mutating `df`."""
    date_columns: list[str] = []

    for col in df.columns:
        series = df[col]

        # 1. Already parsed as datetime
        if pd.api.types.is_datetime64_any_dtype(series):
            date_columns.append(col)
            continue

        # Only inspect string/object columns further to avoid misclassifying numeric IDs
        if not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
            continue

        col_lower = col.lower()
        has_date_keyword = any(keyword in col_lower for keyword in DATE_NAME_KEYWORDS)

        non_null = series.dropna()
        if non_null.empty:
            if has_date_keyword:
                date_columns.append(col)
            continue

        # Sample up to 200 non-null values to verify date parseability without full conversion
        sample = non_null.astype(str).head(200)
        parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
        parse_rate = parsed.notna().mean()

        if parse_rate >= 0.8 or (has_date_keyword and parse_rate >= 0.5):
            date_columns.append(col)

    return date_columns


def load_csv_safely(csv_path: Path) -> tuple[pd.DataFrame | None, str | None]:
    """Load a CSV file in read-only mode and return (DataFrame, error_message)."""
    try:
        df = pd.read_csv(csv_path, low_memory=False)
        return df, None
    except UnicodeDecodeError:
        # Retry with latin-1 encoding if UTF-8 decoding fails
        try:
            df = pd.read_csv(csv_path, encoding="latin-1", low_memory=False)
            return df, None
        except Exception as exc:
            return None, f"Encoding/read error ({type(exc).__name__}): {exc}"
    except pd.errors.EmptyDataError:
        return None, "Empty CSV file (no columns or data found)."
    except pd.errors.ParserError as exc:
        return None, f"CSV parse error: {exc}"
    except (FileNotFoundError, PermissionError, OSError) as exc:
        return None, f"File access error ({type(exc).__name__}): {exc}"
    except Exception as exc:
        return None, f"Unexpected error ({type(exc).__name__}): {exc}"


def inspect_dataset(csv_path: Path, project_root: Path) -> dict:
    """Inspect a single CSV file and print all Phase 2 diagnostic details."""
    try:
        display_path = csv_path.relative_to(project_root)
    except ValueError:
        display_path = csv_path

    separator = "=" * 80
    print(f"\n{separator}")
    print(f"1. DATASET NAME: {csv_path.name} ({display_path})")
    print(separator)

    df, error = load_csv_safely(csv_path)
    if error is not None or df is None:
        print(f"[ERROR] Failed to read {csv_path.name}: {error}")
        return {
            "dataset_name": csv_path.name,
            "status": f"ERROR: {error}",
            "rows": np.nan,
            "columns": np.nan,
            "total_missing": np.nan,
            "columns_with_missing": np.nan,
            "duplicate_rows": np.nan,
            "date_columns_count": np.nan,
            "date_columns": "",
            "memory_mb": np.nan,
        }

    # 2. Number of rows and columns
    num_rows, num_cols = df.shape
    memory_mb = float(np.round(df.memory_usage(deep=True).sum() / (1024 ** 2), 3))
    print(f"\n2. DIMENSIONS: {num_rows:,} rows x {num_cols} columns (Memory: {memory_mb:.3f} MB)")

    # 3. All column names
    print("\n3. COLUMN NAMES:")
    for idx, col in enumerate(df.columns, start=1):
        print(f"   {idx:>2}. {col}")

    # 4. Data types
    print("\n4. DATA TYPES:")
    print(df.dtypes.to_string())

    # 5. First 5 rows
    print("\n5. FIRST 5 ROWS:")
    print(df.head(5).to_string())

    # 6. Missing values in each column
    missing_counts = df.isna().sum()
    missing_pct = np.round((missing_counts / max(num_rows, 1)) * 100, 2)
    missing_df = pd.DataFrame(
        {
            "missing_count": missing_counts,
            "missing_pct": missing_pct,
        }
    )
    print("\n6. MISSING VALUES PER COLUMN:")
    print(missing_df.to_string())

    # 7. Duplicate rows
    duplicate_count = int(df.duplicated().sum())
    print(f"\n7. DUPLICATE ROWS: {duplicate_count:,}")

    # 8. Basic statistical information (separated for readability when both exist)
    print("\n8. BASIC STATISTICAL INFORMATION:")
    numeric_cols = df.select_dtypes(include=[np.number])
    non_numeric_cols = df.select_dtypes(exclude=[np.number])

    if not numeric_cols.empty:
        print("\n   [Numeric Columns Summary]")
        print(numeric_cols.describe().T.to_string())
    else:
        print("\n   [Numeric Columns Summary] None")

    if not non_numeric_cols.empty:
        print("\n   [Categorical / Object Columns Summary]")
        print(non_numeric_cols.describe().T.to_string())
    else:
        print("\n   [Categorical / Object Columns Summary] None")

    # Identify date-related columns (without modifying the DataFrame)
    date_cols = identify_date_columns(df)
    print("\n9. IDENTIFIED DATE-RELATED COLUMNS:")
    if date_cols:
        for col in date_cols:
            print(f"   - {col}")
    else:
        print("   None detected")

    return {
        "dataset_name": csv_path.name,
        "status": "OK",
        "rows": num_rows,
        "columns": num_cols,
        "total_missing": int(missing_counts.sum()),
        "columns_with_missing": int((missing_counts > 0).sum()),
        "duplicate_rows": duplicate_count,
        "date_columns_count": len(date_cols),
        "date_columns": ", ".join(date_cols) if date_cols else "None",
        "memory_mb": memory_mb,
    }


def main() -> None:
    """Run read-only data understanding checks across all CSVs in `data/raw/`."""
    # Configure display options so terminal output is complete and readable
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 140)
    pd.set_option("display.max_colwidth", 60)

    raw_data_dir = get_raw_data_dir()
    project_root = raw_data_dir.parent.parent

    print("E-Commerce Delivery & Customer Experience Analytics")
    print("Phase 2: Data Understanding (Read-Only Inspection)")
    print(f"Raw data directory: {raw_data_dir.relative_to(project_root) if raw_data_dir.is_relative_to(project_root) else raw_data_dir}")

    if not raw_data_dir.exists() or not raw_data_dir.is_dir():
        print(f"[ERROR] Raw data directory not found: {raw_data_dir}")
        return

    # Sort CSV files alphabetically for deterministic output
    csv_files = sorted(raw_data_dir.glob("*.csv"))
    if not csv_files:
        print(f"[WARNING] No CSV files found in {raw_data_dir}")
        return

    print(f"Found {len(csv_files)} CSV file(s) to inspect.")

    summaries = [inspect_dataset(csv_path, project_root) for csv_path in csv_files]
    summary_df = pd.DataFrame(summaries)

    print("\n" + "=" * 80)
    print("OVERALL SUMMARY OF ALL DATASETS")
    print("=" * 80)
    print(summary_df.to_string(index=False))

    ok_df = summary_df[summary_df["status"] == "OK"]
    failed_count = len(summary_df) - len(ok_df)

    print("\nAggregate Totals (Successfully Loaded Datasets):")
    print(f"  - Datasets loaded : {len(ok_df)} / {len(summary_df)}")
    print(f"  - Failed to load  : {failed_count}")
    if not ok_df.empty:
        print(f"  - Total rows      : {int(np.nansum(ok_df['rows'])):,}")
        print(f"  - Total missing   : {int(np.nansum(ok_df['total_missing'])):,}")
        print(f"  - Total duplicates: {int(np.nansum(ok_df['duplicate_rows'])):,}")
        print(f"  - Total memory    : {np.nansum(ok_df['memory_mb']):.3f} MB")


if __name__ == "__main__":
    main()

