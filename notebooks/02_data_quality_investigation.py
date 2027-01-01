"""Phase 2.5: Data Quality Investigation.

Read-only data quality investigation across the Olist e-commerce datasets in
`data/raw/` using Pandas and NumPy. Outputs readable summaries to stdout and
saves the complete report to `reports/data_quality_report.txt`.

This script never modifies, cleans, filters, or synthesizes any data.
"""

from pathlib import Path
import numpy as np
import pandas as pd


def get_project_root() -> Path:
    """Resolve the project root directory using relative paths."""
    if "__file__" in globals():
        # Script lives at <project_root>/notebooks/02_data_quality_investigation.py
        return Path(__file__).resolve().parent.parent

    cwd = Path(".")
    return cwd if (cwd / "data" / "raw").exists() else cwd.parent


def load_csv(raw_dir: Path, filename: str) -> pd.DataFrame:
    """Load a CSV file from `raw_dir` in read-only mode with error handling."""
    file_path = raw_dir / filename
    if not file_path.exists():
        raise FileNotFoundError(f"Required dataset not found: {file_path}")

    try:
        return pd.read_csv(file_path, low_memory=False)
    except UnicodeDecodeError:
        return pd.read_csv(file_path, encoding="latin-1", low_memory=False)


class ReportWriter:
    """Collects report lines and writes them both to stdout and a text file."""

    def __init__(self) -> None:
        self._lines: list[str] = []

    def add(self, text: str = "") -> None:
        """Append text line(s) to the report buffer and print to stdout."""
        print(text)
        self._lines.append(text)

    def add_header(self, title: str) -> None:
        """Add a prominent section header."""
        bar = "=" * 80
        self.add(f"\n{bar}")
        self.add(title)
        self.add(bar)

    def add_subheader(self, title: str) -> None:
        """Add a subsection header."""
        self.add(f"\n--- {title} ---")

    def save(self, output_path: Path) -> None:
        """Persist the complete report to `output_path`."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("\n".join(self._lines) + "\n", encoding="utf-8")


def investigate_orders(orders_df: pd.DataFrame, report: ReportWriter) -> None:
    """Investigate order statuses, delivery date completeness, and date sequences."""
    report.add_header("1. ORDERS DATASET (olist_orders_dataset.csv)")
    total_orders = len(orders_df)
    report.add(f"Total rows: {total_orders:,}")

    # 1a. Count each order_status
    report.add_subheader("1.1 Order Status Distribution")
    status_counts = orders_df["order_status"].value_counts(dropna=False)
    status_pct = np.round((status_counts / max(total_orders, 1)) * 100, 2)
    status_summary = pd.DataFrame({"count": status_counts, "pct": status_pct})
    report.add(status_summary.to_string())

    # 1b. Check missing delivery dates by order_status
    report.add_subheader("1.2 Missing Date Fields by order_status")
    date_cols = [
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    missing_by_status_rows = []
    for status, group in orders_df.groupby("order_status", dropna=False):
        row = {"order_status": status, "total_orders": len(group)}
        for col in date_cols:
            miss_cnt = int(group[col].isna().sum())
            miss_pct = float(np.round((miss_cnt / len(group)) * 100, 2))
            short_name = col.replace("order_", "")
            row[f"{short_name}_missing"] = miss_cnt
            row[f"{short_name}_missing_%"] = miss_pct
        missing_by_status_rows.append(row)

    missing_by_status_df = pd.DataFrame(missing_by_status_rows).sort_values(
        by="total_orders", ascending=False
    )
    report.add(missing_by_status_df.to_string(index=False))

    # 1c. Parse timestamps into temporary Series (without mutating orders_df)
    purchase_ts = pd.to_datetime(orders_df["order_purchase_timestamp"], errors="coerce")
    approved_ts = pd.to_datetime(orders_df["order_approved_at"], errors="coerce")
    carrier_ts = pd.to_datetime(orders_df["order_delivered_carrier_date"], errors="coerce")
    customer_ts = pd.to_datetime(orders_df["order_delivered_customer_date"], errors="coerce")
    estimated_ts = pd.to_datetime(orders_df["order_estimated_delivery_date"], errors="coerce")

    report.add_subheader("1.3 Order Purchase Date Range")
    unparseable_purchase = int(
        (orders_df["order_purchase_timestamp"].notna() & purchase_ts.isna()).sum()
    )
    min_purchase = purchase_ts.min()
    max_purchase = purchase_ts.max()
    span_days = (max_purchase - min_purchase).days if pd.notna(min_purchase) and pd.notna(max_purchase) else np.nan
    report.add(f"Minimum order_purchase_timestamp: {min_purchase}")
    report.add(f"Maximum order_purchase_timestamp: {max_purchase}")
    report.add(f"Time span (days)                : {span_days}")
    report.add(f"Unparseable purchase timestamps : {unparseable_purchase}")

    # 1d. Check invalid chronological date sequences across lifecycle stages
    report.add_subheader("1.4 Invalid Date Sequence Checks")
    sequence_checks = [
        ("approved_at < purchase_timestamp", approved_ts, purchase_ts),
        ("delivered_carrier_date < purchase_timestamp", carrier_ts, purchase_ts),
        ("delivered_carrier_date < approved_at", carrier_ts, approved_ts),
        ("delivered_customer_date < purchase_timestamp", customer_ts, purchase_ts),
        ("delivered_customer_date < approved_at", customer_ts, approved_ts),
        ("delivered_customer_date < delivered_carrier_date", customer_ts, carrier_ts),
        ("estimated_delivery_date < purchase_timestamp", estimated_ts, purchase_ts),
    ]

    seq_results = []
    for label, earlier_should_be_later, baseline in sequence_checks:
        comparable_mask = earlier_should_be_later.notna() & baseline.notna()
        invalid_mask = comparable_mask & (earlier_should_be_later < baseline)
        comparable_count = int(comparable_mask.sum())
        invalid_count = int(invalid_mask.sum())
        invalid_pct = float(
            np.round((invalid_count / max(comparable_count, 1)) * 100, 4)
        )
        seq_results.append(
            {
                "check": label,
                "comparable_rows": comparable_count,
                "invalid_count": invalid_count,
                "invalid_pct": invalid_pct,
            }
        )

    seq_df = pd.DataFrame(seq_results)
    report.add(seq_df.to_string(index=False))

    # Show sample order_ids for any sequence check that flagged anomalies
    for label, earlier_should_be_later, baseline in sequence_checks:
        invalid_mask = earlier_should_be_later.notna() & baseline.notna() & (
            earlier_should_be_later < baseline
        )
        if invalid_mask.any():
            sample_ids = orders_df.loc[invalid_mask, "order_id"].head(5).tolist()
            report.add(f"  Sample order_ids for [{label}]: {sample_ids}")


def investigate_geolocation(geo_df: pd.DataFrame, report: ReportWriter) -> None:
    """Investigate duplicates, ZIP prefix cardinality, and coordinate validity."""
    report.add_header("2. GEOLOCATION DATASET (olist_geolocation_dataset.csv)")
    total_rows = len(geo_df)
    report.add(f"Total rows: {total_rows:,}")

    # 2a. Exact duplicate rows
    report.add_subheader("2.1 Exact Duplicate Rows")
    exact_dups = int(geo_df.duplicated().sum())
    exact_dup_pct = float(np.round((exact_dups / max(total_rows, 1)) * 100, 2))
    unique_rows = total_rows - exact_dups
    report.add(f"Exact duplicate rows: {exact_dups:,} ({exact_dup_pct:.2f}%)")
    report.add(f"Unique rows         : {unique_rows:,}")

    # 2b. Unique ZIP code prefixes
    report.add_subheader("2.2 Unique ZIP Code Prefixes")
    missing_zip = int(geo_df["geolocation_zip_code_prefix"].isna().sum())
    unique_zips = int(geo_df["geolocation_zip_code_prefix"].nunique(dropna=True))
    report.add(f"Unique ZIP code prefixes : {unique_zips:,}")
    report.add(f"Missing ZIP code prefixes: {missing_zip:,}")

    # 2c. Latitude and longitude ranges
    report.add_subheader("2.3 Latitude & Longitude Ranges")
    coord_stats = geo_df[["geolocation_lat", "geolocation_lng"]].agg(
        ["count", "min", "median", "mean", "max", "std"]
    ).T
    coord_stats["missing"] = geo_df[["geolocation_lat", "geolocation_lng"]].isna().sum()
    report.add(coord_stats.to_string())

    # 2d. Identify suspicious coordinates (global bounds, zeros, and outside Brazil)
    report.add_subheader("2.4 Suspicious Coordinates")
    lat = geo_df["geolocation_lat"]
    lng = geo_df["geolocation_lng"]

    invalid_global_mask = (lat < -90) | (lat > 90) | (lng < -180) | (lng > 180)
    zero_coord_mask = (lat == 0) | (lng == 0)

    # Approximate geographic bounds for Brazil (including Atlantic islands)
    outside_brazil_mask = (lat < -34.0) | (lat > 6.0) | (lng < -74.5) | (lng > -28.0)

    report.add(
        f"Globally invalid coordinates (|lat|>90 or |lng|>180) : {int(invalid_global_mask.sum()):,}"
    )
    report.add(
        f"Zero coordinates (lat == 0 or lng == 0)              : {int(zero_coord_mask.sum()):,}"
    )
    report.add(
        "Outside Brazil bounds (lat not in [-34.0, 6.0] or "
        f"lng not in [-74.5, -28.0]): {int(outside_brazil_mask.sum()):,}"
    )

    if outside_brazil_mask.any():
        report.add("\nSample records outside Brazil bounding box (up to 10):")
        sample_cols = [
            "geolocation_zip_code_prefix",
            "geolocation_lat",
            "geolocation_lng",
            "geolocation_city",
            "geolocation_state",
        ]
        report.add(geo_df.loc[outside_brazil_mask, sample_cols].head(10).to_string(index=False))

    # 2e. Distinct coordinates per ZIP code prefix
    report.add_subheader("2.5 Distinct Coordinates per ZIP Code Prefix")
    unique_zip_coords = geo_df.drop_duplicates(
        subset=["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"]
    )
    coords_per_zip = unique_zip_coords.groupby("geolocation_zip_code_prefix").size()

    single_coord_zips = int((coords_per_zip == 1).sum())
    multi_coord_zips = int((coords_per_zip > 1).sum())
    report.add(f"ZIP prefixes with 1 unique coordinate pair  : {single_coord_zips:,}")
    report.add(f"ZIP prefixes with >1 unique coordinate pairs: {multi_coord_zips:,}")

    zip_coord_quantiles = coords_per_zip.quantile([0.0, 0.25, 0.5, 0.75, 0.95, 0.99, 1.0])
    report.add("\nDistribution of unique coordinate pairs per ZIP prefix:")
    report.add(
        f"  min={int(zip_coord_quantiles[0.0])}, "
        f"p25={zip_coord_quantiles[0.25]:.1f}, "
        f"median={zip_coord_quantiles[0.5]:.1f}, "
        f"mean={coords_per_zip.mean():.2f}, "
        f"p75={zip_coord_quantiles[0.75]:.1f}, "
        f"p95={zip_coord_quantiles[0.95]:.1f}, "
        f"p99={zip_coord_quantiles[0.99]:.1f}, "
        f"max={int(zip_coord_quantiles[1.0])}"
    )

    report.add("\nTop 10 ZIP prefixes with the most distinct coordinate pairs:")
    top_zips = coords_per_zip.sort_values(ascending=False).head(10).reset_index(
        name="distinct_coordinate_pairs"
    )
    report.add(top_zips.to_string(index=False))


def investigate_reviews(reviews_df: pd.DataFrame, report: ReportWriter) -> None:
    """Investigate review score distribution, missing text, and multi-review orders."""
    report.add_header("3. REVIEWS DATASET (olist_order_reviews_dataset.csv)")
    total_reviews = len(reviews_df)
    report.add(f"Total rows: {total_reviews:,}")

    # 3a. Review scores from 1 to 5
    report.add_subheader("3.1 Review Score Distribution (1 to 5)")
    score_counts = reviews_df["review_score"].value_counts(dropna=False).sort_index()
    score_pct = np.round((score_counts / max(total_reviews, 1)) * 100, 2)
    score_summary = pd.DataFrame({"count": score_counts, "pct": score_pct})
    report.add(score_summary.to_string())

    valid_scores = reviews_df["review_score"].dropna()
    out_of_range = int(((valid_scores < 1) | (valid_scores > 5)).sum())
    report.add(
        f"\nMean score: {valid_scores.mean():.3f} | Median score: {valid_scores.median():.1f} "
        f"| Out-of-range (not 1-5): {out_of_range}"
    )

    # 3b. Missing percentage for review titles and messages
    report.add_subheader("3.2 Missingness in Review Titles and Messages")
    for col in ["review_comment_title", "review_comment_message"]:
        miss_cnt = int(reviews_df[col].isna().sum())
        miss_pct = float(np.round((miss_cnt / max(total_reviews, 1)) * 100, 2))
        blank_only_cnt = int(
            (reviews_df[col].notna() & (reviews_df[col].astype(str).str.strip() == "")).sum()
        )
        report.add(
            f"{col:<24}: missing={miss_cnt:,} ({miss_pct:.2f}%), "
            f"non-null blank/whitespace={blank_only_cnt:,}"
        )

    both_missing = int(
        (
            reviews_df["review_comment_title"].isna()
            & reviews_df["review_comment_message"].isna()
        ).sum()
    )
    both_present = int(
        (
            reviews_df["review_comment_title"].notna()
            & reviews_df["review_comment_message"].notna()
        ).sum()
    )
    report.add(
        f"Both title & message missing: {both_missing:,} "
        f"({np.round((both_missing / max(total_reviews, 1)) * 100, 2):.2f}%)"
    )
    report.add(
        f"Both title & message present: {both_present:,} "
        f"({np.round((both_present / max(total_reviews, 1)) * 100, 2):.2f}%)"
    )

    # 3c. Multiple reviews associated with orders (and duplicate review_ids)
    report.add_subheader("3.3 Multiple Reviews per Order & Review ID Uniqueness")
    reviews_per_order = reviews_df.groupby("order_id").size()
    multi_review_orders = reviews_per_order[reviews_per_order > 1]
    report.add(f"Unique order_ids in reviews        : {len(reviews_per_order):,}")
    report.add(f"Orders with >1 review              : {len(multi_review_orders):,}")
    report.add(
        f"Total extra rows from multi-reviews: {int((multi_review_orders - 1).sum()):,}"
    )
    if not multi_review_orders.empty:
        report.add(f"Max reviews for a single order     : {int(multi_review_orders.max())}")
        report.add("Distribution of review counts per order:")
        report.add(reviews_per_order.value_counts().sort_index().to_string())

    dup_review_ids = int(reviews_df["review_id"].duplicated().sum())
    report.add(f"\nDuplicate review_id occurrences    : {dup_review_ids:,}")


def investigate_products(products_df: pd.DataFrame, report: ReportWriter) -> None:
    """Investigate missing value patterns and ID uniqueness in products."""
    report.add_header("4. PRODUCTS DATASET (olist_products_dataset.csv)")
    total_products = len(products_df)
    report.add(f"Total rows: {total_products:,}")

    # 4a. Missing values per column
    report.add_subheader("4.1 Missing Values per Column")
    miss_cnt = products_df.isna().sum()
    miss_pct = np.round((miss_cnt / max(total_products, 1)) * 100, 2)
    miss_df = pd.DataFrame({"missing_count": miss_cnt, "missing_pct": miss_pct})
    report.add(miss_df.to_string())

    # 4b. Co-occurrence of missing fields in the same rows
    report.add_subheader("4.2 Co-occurrence of Missing Fields in Same Rows")
    cols_with_missing = [col for col in products_df.columns if products_df[col].isna().any()]
    if cols_with_missing:
        # Build a boolean missingness signature per row to group exact patterns
        missing_matrix = products_df[cols_with_missing].isna()
        pattern_labels = missing_matrix.apply(
            lambda row: ", ".join([col for col, is_na in row.items() if is_na]) or "NO_MISSING",
            axis=1,
        )
        pattern_counts = pattern_labels.value_counts()
        pattern_df = pd.DataFrame(
            {
                "missing_columns_in_row": pattern_counts.index,
                "row_count": pattern_counts.values,
                "pct": np.round((pattern_counts.values / max(total_products, 1)) * 100, 2),
            }
        )
        report.add(pattern_df.to_string(index=False))
    else:
        report.add("No missing values detected in any column.")

    # 4c. Duplicate product IDs
    report.add_subheader("4.3 Duplicate Product IDs")
    unique_pids = int(products_df["product_id"].nunique(dropna=True))
    dup_pids = int(products_df["product_id"].duplicated().sum())
    exact_dups = int(products_df.duplicated().sum())
    report.add(f"Unique product_id values    : {unique_pids:,}")
    report.add(f"Duplicate product_id count  : {dup_pids:,}")
    report.add(f"Exact duplicate product rows: {exact_dups:,}")


def check_key_uniqueness(
    df: pd.DataFrame,
    dataset_name: str,
    key_cols: list[str],
) -> dict:
    """Evaluate uniqueness and nullness of a single or composite primary key."""
    total_rows = len(df)
    null_key_rows = int(df[key_cols].isna().any(axis=1).sum())
    non_null_df = df.dropna(subset=key_cols)
    unique_keys = len(non_null_df.drop_duplicates(subset=key_cols))
    duplicate_occurrences = len(non_null_df) - unique_keys
    return {
        "dataset": dataset_name,
        "key_columns": ", ".join(key_cols),
        "total_rows": total_rows,
        "null_key_rows": null_key_rows,
        "unique_keys": unique_keys,
        "duplicate_keys": duplicate_occurrences,
        "is_unique_and_non_null": (null_key_rows == 0) and (duplicate_occurrences == 0),
    }


def check_referential_integrity(
    child_df: pd.DataFrame,
    child_name: str,
    child_col: str,
    parent_df: pd.DataFrame,
    parent_name: str,
    parent_col: str,
) -> dict:
    """Check whether foreign key values in `child_df` exist in `parent_df`."""
    child_non_null = child_df[child_col].dropna()
    parent_keys = set(parent_df[parent_col].dropna().unique())

    orphan_row_mask = ~child_non_null.isin(parent_keys)
    orphan_rows = int(orphan_row_mask.sum())
    distinct_child_keys = int(child_non_null.nunique())
    orphan_distinct_keys = int(child_non_null[orphan_row_mask].nunique())

    # Coverage from parent side (parents with at least one matching child row)
    child_keys_set = set(child_non_null.unique())
    parents_without_child = len(parent_keys - child_keys_set)

    return {
        "relationship": f"{child_name}.{child_col} -> {parent_name}.{parent_col}",
        "child_rows": len(child_df),
        "child_nulls": int(child_df[child_col].isna().sum()),
        "orphan_child_rows": orphan_rows,
        "distinct_child_keys": distinct_child_keys,
        "orphan_distinct_keys": orphan_distinct_keys,
        "parent_keys_without_child": parents_without_child,
    }


def investigate_relationships(datasets: dict[str, pd.DataFrame], report: ReportWriter) -> None:
    """Validate primary keys and foreign-key relationships across all tables."""
    report.add_header("5. RELATIONSHIP VALIDATION")

    # 5a. Primary key uniqueness checks
    report.add_subheader("5.1 Primary Key Uniqueness Checks")
    pk_specs = [
        ("customers", ["customer_id"]),
        ("orders", ["order_id"]),
        ("order_items", ["order_id", "order_item_id"]),
        ("order_payments", ["order_id", "payment_sequential"]),
        ("order_reviews", ["review_id"]),
        ("order_reviews", ["review_id", "order_id"]),
        ("products", ["product_id"]),
        ("sellers", ["seller_id"]),
        ("category_translation", ["product_category_name"]),
    ]

    pk_results = [
        check_key_uniqueness(datasets[name], name, cols) for name, cols in pk_specs
    ]
    pk_df = pd.DataFrame(pk_results)
    report.add(pk_df.to_string(index=False))

    # Note customer_unique_id cardinality vs customer_id
    unique_cust_ids = int(datasets["customers"]["customer_id"].nunique())
    unique_persons = int(datasets["customers"]["customer_unique_id"].nunique())
    report.add(
        f"\nNote on customers: {unique_cust_ids:,} customer_id values map to "
        f"{unique_persons:,} customer_unique_id values (repeat customers receive a new customer_id per order)."
    )

    # 5b. Foreign key / referential integrity checks
    report.add_subheader("5.2 Foreign Key & Referential Integrity Checks")
    fk_specs = [
        ("order_items", "order_id", "orders", "order_id"),
        ("order_payments", "order_id", "orders", "order_id"),
        ("order_reviews", "order_id", "orders", "order_id"),
        ("orders", "customer_id", "customers", "customer_id"),
        ("order_items", "product_id", "products", "product_id"),
        ("order_items", "seller_id", "sellers", "seller_id"),
        ("products", "product_category_name", "category_translation", "product_category_name"),
    ]

    fk_results = [
        check_referential_integrity(
            datasets[c_tbl], c_tbl, c_col, datasets[p_tbl], p_tbl, p_col
        )
        for c_tbl, c_col, p_tbl, p_col in fk_specs
    ]
    fk_df = pd.DataFrame(fk_results)
    report.add(fk_df.to_string(index=False))

    # Inspect unmapped product categories if any exist
    prod_cats = set(datasets["products"]["product_category_name"].dropna().unique())
    trans_cats = set(datasets["category_translation"]["product_category_name"].dropna().unique())
    unmapped_cats = sorted(prod_cats - trans_cats)
    if unmapped_cats:
        report.add(f"\nProduct categories missing from translation table ({len(unmapped_cats)}): {unmapped_cats}")


def main() -> None:
    """Execute Phase 2.5 data quality investigation and save the report."""
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 160)

    project_root = get_project_root()
    raw_dir = project_root / "data" / "raw"
    report_path = project_root / "reports" / "data_quality_report.txt"

    report = ReportWriter()
    report.add("E-Commerce Delivery & Customer Experience Analytics")
    report.add("Phase 2.5: Data Quality Investigation Report (Read-Only)")

    required_files = {
        "orders": "olist_orders_dataset.csv",
        "customers": "olist_customers_dataset.csv",
        "geolocation": "olist_geolocation_dataset.csv",
        "order_items": "olist_order_items_dataset.csv",
        "order_payments": "olist_order_payments_dataset.csv",
        "order_reviews": "olist_order_reviews_dataset.csv",
        "products": "olist_products_dataset.csv",
        "sellers": "olist_sellers_dataset.csv",
        "category_translation": "product_category_name_translation.csv",
    }

    datasets: dict[str, pd.DataFrame] = {}
    for key, filename in required_files.items():
        try:
            datasets[key] = load_csv(raw_dir, filename)
        except Exception as exc:
            report.add(f"[ERROR] Could not load {filename}: {exc}")
            report.save(report_path)
            return

    investigate_orders(datasets["orders"], report)
    investigate_geolocation(datasets["geolocation"], report)
    investigate_reviews(datasets["order_reviews"], report)
    investigate_products(datasets["products"], report)
    investigate_relationships(datasets, report)

    report.save(report_path)
    print(f"\nReport successfully saved to: {report_path.relative_to(project_root)}")


if __name__ == "__main__":
    main()

