"""Phase 3: Data Cleaning and Preprocessing.

Cleans and standardizes all 9 raw Olist e-commerce CSV datasets from
`data/raw/`, writes the processed CSVs to `data/processed/`, validates row
counts, missing values, duplicates, and primary keys, and saves a detailed
summary report to `reports/data_cleaning_report.txt`.

Raw CSV files are never modified, and no synthetic data is generated.
"""

from pathlib import Path
import numpy as np
import pandas as pd

# Approximate geographic bounding box for Brazil (including Atlantic islands)
BRAZIL_LAT_MIN = -34.0
BRAZIL_LAT_MAX = 6.0
BRAZIL_LNG_MIN = -74.5
BRAZIL_LNG_MAX = -28.0

# Expected mapping of logical dataset names to CSV filenames
DATASET_FILES: dict[str, str] = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}

# Primary key definitions for post-cleaning validation
PRIMARY_KEYS: dict[str, list[str]] = {
    "customers": ["customer_id"],
    "orders": ["order_id"],
    "order_items": ["order_id", "order_item_id"],
    "order_payments": ["order_id", "payment_sequential"],
    "order_reviews": ["review_id", "order_id"],
    "products": ["product_id"],
    "sellers": ["seller_id"],
    "category_translation": ["product_category_name"],
}


def get_project_root() -> Path:
    """Resolve project root directory using pathlib relative to this script."""
    if "__file__" in globals():
        return Path(__file__).resolve().parent.parent

    cwd = Path(".")
    return cwd if (cwd / "data" / "raw").exists() else cwd.parent


class CleaningReport:
    """Buffers cleaning logs and writes them to stdout and a report file."""

    def __init__(self) -> None:
        self._lines: list[str] = []

    def log(self, text: str = "") -> None:
        """Print text to stdout and append to the report buffer."""
        print(text)
        self._lines.append(text)

    def header(self, title: str) -> None:
        """Log a formatted section header."""
        bar = "=" * 80
        self.log(f"\n{bar}")
        self.log(title)
        self.log(bar)

    def save(self, path: Path) -> None:
        """Write buffered report lines to `path`."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self._lines) + "\n", encoding="utf-8")


def read_raw_csv(
    raw_dir: Path,
    filename: str,
    dtype: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Read a CSV from `raw_dir` safely, handling UTF-8 BOM and encoding fallback."""
    file_path = raw_dir / filename
    if not file_path.exists():
        raise FileNotFoundError(f"Raw dataset missing: {file_path}")

    try:
        # utf-8-sig automatically strips UTF-8 BOM if present
        return pd.read_csv(file_path, dtype=dtype, encoding="utf-8-sig", low_memory=False)
    except UnicodeDecodeError:
        return pd.read_csv(file_path, dtype=dtype, encoding="latin-1", low_memory=False)


def standardize_zip_prefix(series: pd.Series) -> pd.Series:
    """Preserve ZIP code prefixes as zero-padded 5-character strings."""
    cleaned = series.astype("string").str.strip()
    # Pad numeric 1-5 digit prefixes to 5 characters while preserving <NA>
    return cleaned.where(cleaned.isna(), cleaned.str.zfill(5))


def clean_customers(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean customers: preserve IDs and keep ZIP prefixes as 5-char strings."""
    cleaned = df.copy()

    # Standardize ZIP prefix as 5-character string and trim text fields
    cleaned["customer_zip_code_prefix"] = standardize_zip_prefix(
        cleaned["customer_zip_code_prefix"]
    )
    cleaned["customer_city"] = cleaned["customer_city"].astype("string").str.strip()
    cleaned["customer_state"] = (
        cleaned["customer_state"].astype("string").str.strip().str.upper()
    )

    missing_summary = cleaned.isna().sum()
    report.log("[1. CUSTOMERS]")
    report.log(f"  Rows: {len(df):,} -> {len(cleaned):,} (no records removed)")
    report.log(f"  Unique customer_id: {cleaned['customer_id'].nunique():,}")
    report.log(f"  Unique customer_unique_id: {cleaned['customer_unique_id'].nunique():,}")
    report.log(f"  ZIP dtype: {cleaned['customer_zip_code_prefix'].dtype}")
    report.log(f"  Missing values total: {int(missing_summary.sum())}")
    return cleaned


def clean_geolocation(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean geolocation: deduplicate exact rows and flag out-of-Brazil coordinates."""
    cleaned = df.copy()

    # Standardize ZIP prefix as 5-character string and trim city/state
    cleaned["geolocation_zip_code_prefix"] = standardize_zip_prefix(
        cleaned["geolocation_zip_code_prefix"]
    )
    cleaned["geolocation_city"] = cleaned["geolocation_city"].astype("string").str.strip()
    cleaned["geolocation_state"] = (
        cleaned["geolocation_state"].astype("string").str.strip().str.upper()
    )

    # Remove exact duplicate rows only; repeated ZIP codes with distinct coordinates are kept
    original_rows = len(cleaned)
    cleaned = cleaned.drop_duplicates().reset_index(drop=True)
    exact_dups_removed = original_rows - len(cleaned)

    # Flag coordinates outside the approximate Brazil bounding box without dropping rows
    lat = pd.to_numeric(cleaned["geolocation_lat"], errors="coerce")
    lng = pd.to_numeric(cleaned["geolocation_lng"], errors="coerce")
    cleaned["geolocation_lat"] = lat
    cleaned["geolocation_lng"] = lng
    cleaned["is_outside_brazil_bbox"] = (
        lat.isna()
        | lng.isna()
        | (lat < BRAZIL_LAT_MIN)
        | (lat > BRAZIL_LAT_MAX)
        | (lng < BRAZIL_LNG_MIN)
        | (lng > BRAZIL_LNG_MAX)
    )

    flagged_count = int(cleaned["is_outside_brazil_bbox"].sum())
    report.log("[2. GEOLOCATION]")
    report.log(
        f"  Rows: {original_rows:,} -> {len(cleaned):,} "
        f"(removed {exact_dups_removed:,} exact duplicate rows)"
    )
    report.log(
        f"  Unique ZIP prefixes preserved: {cleaned['geolocation_zip_code_prefix'].nunique():,}"
    )
    report.log(
        f"  Flagged coordinates outside Brazil bbox (is_outside_brazil_bbox=True): {flagged_count:,}"
    )
    return cleaned


def clean_order_items(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean order items: parse shipping_limit_date and validate price/freight."""
    cleaned = df.copy()

    # Parse shipping_limit_date to datetime without dropping records
    cleaned["shipping_limit_date"] = pd.to_datetime(
        cleaned["shipping_limit_date"], errors="coerce"
    )
    cleaned["price"] = pd.to_numeric(cleaned["price"], errors="coerce")
    cleaned["freight_value"] = pd.to_numeric(cleaned["freight_value"], errors="coerce")

    invalid_price = int((cleaned["price"] <= 0).sum())
    negative_freight = int((cleaned["freight_value"] < 0).sum())
    zero_freight = int((cleaned["freight_value"] == 0).sum())
    unparseable_ship_dt = int(
        (df["shipping_limit_date"].notna() & cleaned["shipping_limit_date"].isna()).sum()
    )

    report.log("[3. ORDER ITEMS]")
    report.log(f"  Rows: {len(df):,} -> {len(cleaned):,} (all valid items preserved)")
    report.log(f"  Unparseable shipping_limit_date: {unparseable_ship_dt}")
    report.log(
        f"  price range: [{cleaned['price'].min():.2f}, {cleaned['price'].max():.2f}] "
        f"(<= 0 count: {invalid_price})"
    )
    report.log(
        f"  freight_value range: [{cleaned['freight_value'].min():.2f}, "
        f"{cleaned['freight_value'].max():.2f}] (< 0 count: {negative_freight}, "
        f"== 0 count: {zero_freight})"
    )
    return cleaned


def clean_payments(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean payments: validate numeric values while preserving all transactions."""
    cleaned = df.copy()

    cleaned["payment_type"] = cleaned["payment_type"].astype("string").str.strip()
    cleaned["payment_sequential"] = pd.to_numeric(
        cleaned["payment_sequential"], errors="coerce"
    ).astype("Int64")
    cleaned["payment_installments"] = pd.to_numeric(
        cleaned["payment_installments"], errors="coerce"
    ).astype("Int64")
    cleaned["payment_value"] = pd.to_numeric(cleaned["payment_value"], errors="coerce")

    negative_payments = int((cleaned["payment_value"] < 0).sum())
    zero_payments = int((cleaned["payment_value"] == 0).sum())
    multi_payment_orders = int((cleaned.groupby("order_id").size() > 1).sum())

    report.log("[4. PAYMENTS]")
    report.log(f"  Rows: {len(df):,} -> {len(cleaned):,} (all transactions preserved)")
    report.log(f"  Orders with multiple payment transactions: {multi_payment_orders:,}")
    report.log(
        f"  payment_value range: [{cleaned['payment_value'].min():.2f}, "
        f"{cleaned['payment_value'].max():.2f}] (< 0 count: {negative_payments}, "
        f"== 0 count: {zero_payments})"
    )
    return cleaned


def clean_reviews(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean reviews: validate scores 1-5, parse dates, preserve NULL text & duplicates."""
    cleaned = df.copy()

    # Parse review dates while keeping missing comments/titles as NULL
    cleaned["review_creation_date"] = pd.to_datetime(
        cleaned["review_creation_date"], errors="coerce"
    )
    cleaned["review_answer_timestamp"] = pd.to_datetime(
        cleaned["review_answer_timestamp"], errors="coerce"
    )

    # Validate review_score is within [1, 5] without deleting rows
    cleaned["review_score"] = pd.to_numeric(
        cleaned["review_score"], errors="coerce"
    ).astype("Int64")
    out_of_range_scores = int(
        ((cleaned["review_score"] < 1) | (cleaned["review_score"] > 5)).fillna(False).sum()
    )
    cleaned["is_valid_review_score"] = cleaned["review_score"].between(1, 5).fillna(False)

    dup_review_ids = int(cleaned["review_id"].duplicated().sum())
    multi_review_orders = int((cleaned.groupby("order_id").size() > 1).sum())

    report.log("[5. REVIEWS]")
    report.log(f"  Rows: {len(df):,} -> {len(cleaned):,} (multi-reviews & review_ids preserved)")
    report.log(
        f"  Review scores outside [1, 5]: {out_of_range_scores} "
        f"(mean score: {cleaned['review_score'].mean():.3f})"
    )
    report.log(
        f"  Missing titles (NULL preserved): {int(cleaned['review_comment_title'].isna().sum()):,} | "
        f"Missing messages (NULL preserved): {int(cleaned['review_comment_message'].isna().sum()):,}"
    )
    report.log(
        f"  Orders with >1 review: {multi_review_orders:,} | "
        f"Preserved duplicate review_ids: {dup_review_ids:,}"
    )
    return cleaned


def clean_orders(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean orders: parse timestamps, preserve NULLs/statuses, flag invalid date sequences."""
    cleaned = df.copy()

    cleaned["order_status"] = cleaned["order_status"].astype("string").str.strip()

    timestamp_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for col in timestamp_cols:
        cleaned[col] = pd.to_datetime(cleaned[col], errors="coerce")

    purchase = cleaned["order_purchase_timestamp"]
    approved = cleaned["order_approved_at"]
    carrier = cleaned["order_delivered_carrier_date"]
    customer = cleaned["order_delivered_customer_date"]
    estimated = cleaned["order_estimated_delivery_date"]

    # Create boolean flags for chronological anomalies without altering raw dates
    cleaned["flag_approved_before_purchase"] = (
        approved.notna() & purchase.notna() & (approved < purchase)
    )
    cleaned["flag_carrier_before_purchase"] = (
        carrier.notna() & purchase.notna() & (carrier < purchase)
    )
    cleaned["flag_carrier_before_approved"] = (
        carrier.notna() & approved.notna() & (carrier < approved)
    )
    cleaned["flag_customer_before_purchase"] = (
        customer.notna() & purchase.notna() & (customer < purchase)
    )
    cleaned["flag_customer_before_approved"] = (
        customer.notna() & approved.notna() & (customer < approved)
    )
    cleaned["flag_customer_before_carrier"] = (
        customer.notna() & carrier.notna() & (customer < carrier)
    )
    cleaned["flag_estimated_before_purchase"] = (
        estimated.notna() & purchase.notna() & (estimated < purchase)
    )

    flag_cols = [
        "flag_approved_before_purchase",
        "flag_carrier_before_purchase",
        "flag_carrier_before_approved",
        "flag_customer_before_purchase",
        "flag_customer_before_approved",
        "flag_customer_before_carrier",
        "flag_estimated_before_purchase",
    ]
    cleaned["has_invalid_date_sequence"] = cleaned[flag_cols].any(axis=1)

    report.log("[6. ORDERS]")
    report.log(f"  Rows: {len(df):,} -> {len(cleaned):,} (all order statuses preserved)")
    report.log(
        f"  Preserved NULL order_delivered_customer_date: "
        f"{int(cleaned['order_delivered_customer_date'].isna().sum()):,}"
    )
    for col in flag_cols + ["has_invalid_date_sequence"]:
        report.log(f"  {col}: {int(cleaned[col].sum()):,}")
    return cleaned


def clean_products(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean products: fill missing category with 'unknown', keep NULL dimensions."""
    cleaned = df.copy()

    missing_cats_before = int(cleaned["product_category_name"].isna().sum())
    cleaned["product_category_name"] = (
        cleaned["product_category_name"]
        .astype("string")
        .str.strip()
        .fillna("unknown")
    )

    # Validate numerical attributes while keeping missing physical dimensions as NULL
    int_like_cols = [
        "product_name_lenght",
        "product_description_lenght",
        "product_photos_qty",
    ]
    float_cols = [
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    ]

    for col in int_like_cols:
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce").astype("Int64")
    for col in float_cols:
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    num_validation_notes = []
    for col in int_like_cols + float_cols:
        neg_cnt = int((cleaned[col] < 0).fillna(False).sum())
        zero_cnt = int((cleaned[col] == 0).fillna(False).sum())
        null_cnt = int(cleaned[col].isna().sum())
        num_validation_notes.append(
            f"{col}: nulls={null_cnt}, <0={neg_cnt}, ==0={zero_cnt}, "
            f"min={cleaned[col].min()}, max={cleaned[col].max()}"
        )

    report.log("[7. PRODUCTS]")
    report.log(f"  Rows: {len(df):,} -> {len(cleaned):,} (all product_ids preserved)")
    report.log(f"  Replaced missing product_category_name with 'unknown': {missing_cats_before:,}")
    report.log("  Numerical attribute validation:")
    for note in num_validation_notes:
        report.log(f"    - {note}")
    return cleaned


def clean_sellers(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean sellers: preserve seller_ids and keep ZIP prefixes as 5-char strings."""
    cleaned = df.copy()

    cleaned["seller_zip_code_prefix"] = standardize_zip_prefix(
        cleaned["seller_zip_code_prefix"]
    )
    cleaned["seller_city"] = cleaned["seller_city"].astype("string").str.strip()
    cleaned["seller_state"] = (
        cleaned["seller_state"].astype("string").str.strip().str.upper()
    )

    report.log("[8. SELLERS]")
    report.log(f"  Rows: {len(df):,} -> {len(cleaned):,} (all seller_ids preserved)")
    report.log(f"  ZIP dtype: {cleaned['seller_zip_code_prefix'].dtype}")
    report.log(f"  Missing values total: {int(cleaned.isna().sum().sum())}")
    return cleaned


def clean_category_translation(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Clean category translation: trim strings while preserving all mappings."""
    cleaned = df.copy()

    cleaned["product_category_name"] = (
        cleaned["product_category_name"].astype("string").str.strip()
    )
    cleaned["product_category_name_english"] = (
        cleaned["product_category_name_english"].astype("string").str.strip()
    )

    report.log("[9. CATEGORY TRANSLATION]")
    report.log(f"  Rows: {len(df):,} -> {len(cleaned):,} (all category mappings preserved)")
    report.log(f"  Missing values total: {int(cleaned.isna().sum().sum())}")
    return cleaned


def check_primary_key(df: pd.DataFrame, key_cols: list[str]) -> tuple[bool, int, int]:
    """Return (is_unique_and_non_null, null_rows, duplicate_key_rows)."""
    null_rows = int(df[key_cols].isna().any(axis=1).sum())
    non_null = df.dropna(subset=key_cols)
    dup_rows = len(non_null) - len(non_null.drop_duplicates(subset=key_cols))
    return (null_rows == 0 and dup_rows == 0), null_rows, dup_rows


def validate_outputs(
    raw_dfs: dict[str, pd.DataFrame],
    cleaned_dfs: dict[str, pd.DataFrame],
    processed_dir: Path,
    report: CleaningReport,
) -> None:
    """Validate row counts, missingness, duplicates, primary keys, and saved files."""
    report.header("POST-CLEANING VALIDATION SUMMARY")

    validation_rows = []
    for key, filename in DATASET_FILES.items():
        raw_df = raw_dfs[key]
        proc_df = cleaned_dfs[key]
        output_file = processed_dir / filename

        raw_rows = len(raw_df)
        proc_rows = len(proc_df)
        raw_missing = int(raw_df.isna().sum().sum())
        proc_missing = int(proc_df.isna().sum().sum())
        raw_dups = int(raw_df.duplicated().sum())
        proc_dups = int(proc_df.duplicated().sum())

        if key in PRIMARY_KEYS:
            pk_cols = PRIMARY_KEYS[key]
            pk_valid, pk_nulls, pk_dups = check_primary_key(proc_df, pk_cols)
            pk_status = f"{'PASS' if pk_valid else 'FAIL'} ({'+'.join(pk_cols)})"
        else:
            pk_nulls, pk_dups = 0, 0
            pk_status = "N/A (multi-point geo table)"

        validation_rows.append(
            {
                "dataset": key,
                "raw_rows": raw_rows,
                "processed_rows": proc_rows,
                "row_diff": proc_rows - raw_rows,
                "raw_missing": raw_missing,
                "processed_missing": proc_missing,
                "raw_exact_dups": raw_dups,
                "processed_exact_dups": proc_dups,
                "pk_uniqueness": pk_status,
                "pk_dups": pk_dups,
                "saved_exists": output_file.exists(),
            }
        )

    val_df = pd.DataFrame(validation_rows)
    report.log(val_df.to_string(index=False))

    # Verify untranslated product categories are preserved rather than discarded
    prod_cats = set(cleaned_dfs["products"]["product_category_name"].dropna().unique())
    trans_cats = set(
        cleaned_dfs["category_translation"]["product_category_name"].dropna().unique()
    )
    untranslated = sorted(prod_cats - trans_cats)
    report.log(
        f"\nUntranslated product categories preserved in products ({len(untranslated)}): "
        f"{untranslated}"
    )

    # Confirm all 9 processed CSV files were created on disk
    saved_count = int(val_df["saved_exists"].sum())
    report.log(f"\nProcessed datasets verified on disk: {saved_count} / {len(DATASET_FILES)}")
    if saved_count != len(DATASET_FILES):
        raise RuntimeError(
            f"Expected {len(DATASET_FILES)} processed datasets, found {saved_count}."
        )


def main() -> None:
    """Execute Phase 3 data cleaning across all 9 Olist datasets."""
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 160)

    project_root = get_project_root()
    raw_dir = project_root / "data" / "raw"
    processed_dir = project_root / "data" / "processed"
    report_path = project_root / "reports" / "data_cleaning_report.txt"

    processed_dir.mkdir(parents=True, exist_ok=True)
    report = CleaningReport()
    report.log("E-Commerce Delivery & Customer Experience Analytics")
    report.log("Phase 3: Data Cleaning and Preprocessing Report")
    report.header("DATASET CLEANING LOG")

    # Force ZIP code prefixes to be read as strings so leading zeros are preserved
    zip_dtypes: dict[str, dict[str, str]] = {
        "customers": {"customer_zip_code_prefix": "string"},
        "geolocation": {"geolocation_zip_code_prefix": "string"},
        "sellers": {"seller_zip_code_prefix": "string"},
    }

    cleaners = {
        "customers": clean_customers,
        "geolocation": clean_geolocation,
        "order_items": clean_order_items,
        "order_payments": clean_payments,
        "order_reviews": clean_reviews,
        "orders": clean_orders,
        "products": clean_products,
        "sellers": clean_sellers,
        "category_translation": clean_category_translation,
    }

    raw_dfs: dict[str, pd.DataFrame] = {}
    cleaned_dfs: dict[str, pd.DataFrame] = {}

    for key, filename in DATASET_FILES.items():
        try:
            raw_df = read_raw_csv(raw_dir, filename, dtype=zip_dtypes.get(key))
            cleaned_df = cleaners[key](raw_df, report)

            output_path = processed_dir / filename
            cleaned_df.to_csv(output_path, index=False, encoding="utf-8")

            raw_dfs[key] = raw_df
            cleaned_dfs[key] = cleaned_df
        except Exception as exc:
            report.log(f"[ERROR] Failed processing {filename}: {exc}")
            report.save(report_path)
            raise

    validate_outputs(raw_dfs, cleaned_dfs, processed_dir, report)
    report.save(report_path)
    print(f"\nCleaning report saved to: {report_path.relative_to(project_root)}")


if __name__ == "__main__":
    main()

