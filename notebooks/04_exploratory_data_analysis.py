"""Phase 4: Exploratory Data Analysis (EDA).

Reads cleaned datasets from `data/processed/`, performs comprehensive analysis
across Delivery Performance, Customer Satisfaction, Sales & Products, Seller
Performance, and Regional Analysis, generates Matplotlib/Seaborn PNGs and
Plotly HTML charts in `reports/figures/`, and writes numerical findings to
`reports/eda_summary.txt`.

Rules enforced:
- Read-only access to `data/processed/` (no raw or processed files modified).
- Explicit grain documentation for every analytical table and metric.
- No revenue double-counting (payments and items aggregated before joins).
- Invalid date sequences and undelivered orders excluded from primary delivery
  KPIs, with exclusion counts explicitly reported.
"""

import os
from pathlib import Path
import tempfile

# Ensure Matplotlib uses a writable config/cache directory in restricted environments
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "matplotlib_cache"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import seaborn as sns


def get_project_root() -> Path:
    """Resolve the project root directory using relative paths."""
    if "__file__" in globals():
        return Path(__file__).resolve().parent.parent

    cwd = Path(".")
    return cwd if (cwd / "data" / "processed").exists() else cwd.parent


class SummaryLogger:
    """Collects numerical EDA outputs and writes them to stdout and a report file."""

    def __init__(self) -> None:
        self._lines: list[str] = []

    def log(self, text: str = "") -> None:
        """Print line(s) and store them in the report buffer."""
        print(text)
        self._lines.append(text)

    def section(self, title: str) -> None:
        """Log a top-level section banner."""
        bar = "=" * 88
        self.log(f"\n{bar}")
        self.log(title)
        self.log(bar)

    def subsection(self, title: str) -> None:
        """Log a subsection heading."""
        self.log(f"\n--- {title} ---")

    def save(self, path: Path) -> None:
        """Save all logged lines to `path`."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self._lines) + "\n", encoding="utf-8")


def load_processed_datasets(processed_dir: Path) -> dict[str, pd.DataFrame]:
    """Load all 9 processed CSVs with proper data types and parsed timestamps."""
    required = {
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

    for name, fname in required.items():
        if not (processed_dir / fname).exists():
            raise FileNotFoundError(f"Processed dataset not found: {processed_dir / fname}")

    customers = pd.read_csv(
        processed_dir / required["customers"],
        dtype={"customer_zip_code_prefix": "string"},
    )
    geolocation = pd.read_csv(
        processed_dir / required["geolocation"],
        dtype={"geolocation_zip_code_prefix": "string"},
    )
    order_items = pd.read_csv(
        processed_dir / required["order_items"],
        parse_dates=["shipping_limit_date"],
    )
    order_payments = pd.read_csv(processed_dir / required["order_payments"])
    order_reviews = pd.read_csv(
        processed_dir / required["order_reviews"],
        parse_dates=["review_creation_date", "review_answer_timestamp"],
    )
    orders = pd.read_csv(
        processed_dir / required["orders"],
        parse_dates=[
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
    )
    products = pd.read_csv(processed_dir / required["products"])
    sellers = pd.read_csv(
        processed_dir / required["sellers"],
        dtype={"seller_zip_code_prefix": "string"},
    )
    category_translation = pd.read_csv(processed_dir / required["category_translation"])

    return {
        "customers": customers,
        "geolocation": geolocation,
        "order_items": order_items,
        "order_payments": order_payments,
        "order_reviews": order_reviews,
        "orders": orders,
        "products": products,
        "sellers": sellers,
        "category_translation": category_translation,
    }


def build_valid_delivered_orders(
    orders: pd.DataFrame,
    logger: SummaryLogger,
) -> pd.DataFrame:
    """Build primary delivery KPI dataset (delivered + valid dates + valid sequence).

    Grain: 1 row per `order_id`.
    """
    total_orders = len(orders)
    delivered_mask = orders["order_status"] == "delivered"
    undelivered_excluded = int((~delivered_mask).sum())

    delivered = orders.loc[delivered_mask].copy()
    valid_dates_mask = (
        delivered["order_purchase_timestamp"].notna()
        & delivered["order_delivered_customer_date"].notna()
        & delivered["order_estimated_delivery_date"].notna()
    )
    missing_dates_excluded = int((~valid_dates_mask).sum())

    delivered_with_dates = delivered.loc[valid_dates_mask].copy()
    invalid_seq_mask = delivered_with_dates["has_invalid_date_sequence"].fillna(False).astype(bool)
    invalid_seq_excluded = int(invalid_seq_mask.sum())

    valid_delivered = delivered_with_dates.loc[~invalid_seq_mask].copy()

    # Compute delivery metrics in continuous days
    valid_delivered["delivery_time_days"] = (
        valid_delivered["order_delivered_customer_date"]
        - valid_delivered["order_purchase_timestamp"]
    ).dt.total_seconds() / 86400.0

    valid_delivered["estimated_time_days"] = (
        valid_delivered["order_estimated_delivery_date"]
        - valid_delivered["order_purchase_timestamp"]
    ).dt.total_seconds() / 86400.0

    # Positive delay means delivered after estimated timestamp; negative means early
    valid_delivered["delay_vs_estimated_days"] = (
        valid_delivered["order_delivered_customer_date"]
        - valid_delivered["order_estimated_delivery_date"]
    ).dt.total_seconds() / 86400.0

    valid_delivered["is_late"] = (
        valid_delivered["order_delivered_customer_date"]
        > valid_delivered["order_estimated_delivery_date"]
    )
    valid_delivered["is_on_time"] = ~valid_delivered["is_late"]
    valid_delivered["purchase_month"] = (
        valid_delivered["order_purchase_timestamp"].dt.to_period("M").astype(str)
    )

    logger.subsection("Primary Delivery Cohort Filtering (Grain: 1 row per order_id)")
    logger.log(f"Total orders in dataset                                  : {total_orders:,}")
    logger.log(f"Excluded - undelivered orders (status != 'delivered')    : {undelivered_excluded:,}")
    logger.log(f"Excluded - delivered orders with missing delivery/est dt : {missing_dates_excluded:,}")
    logger.log(f"Excluded - delivered orders with invalid date sequences  : {invalid_seq_excluded:,}")
    logger.log(f"Final valid delivered orders cohort                      : {len(valid_delivered):,}")

    return valid_delivered


def analyze_delivery_performance(
    valid_delivered: pd.DataFrame,
    customers: pd.DataFrame,
    logger: SummaryLogger,
) -> dict[str, pd.DataFrame | float | int]:
    """Section 1: Compute delivery KPIs, monthly trends, and state-level delays."""
    logger.section("SECTION 1: DELIVERY PERFORMANCE")
    logger.log("Grain: 1 row per valid delivered order (order_id).")
    logger.log("On-time definition: order_delivered_customer_date <= order_estimated_delivery_date.")

    n_orders = len(valid_delivered)
    avg_delivery_days = float(valid_delivered["delivery_time_days"].mean())
    median_delivery_days = float(valid_delivered["delivery_time_days"].median())
    p90_delivery_days = float(valid_delivered["delivery_time_days"].quantile(0.90))
    std_delivery_days = float(valid_delivered["delivery_time_days"].std())

    avg_estimated_days = float(valid_delivered["estimated_time_days"].mean())
    median_estimated_days = float(valid_delivered["estimated_time_days"].median())
    avg_delay_days = float(valid_delivered["delay_vs_estimated_days"].mean())
    median_delay_days = float(valid_delivered["delay_vs_estimated_days"].median())

    on_time_count = int(valid_delivered["is_on_time"].sum())
    late_count = int(valid_delivered["is_late"].sum())
    on_time_pct = float(np.round((on_time_count / n_orders) * 100, 2))
    late_pct = float(np.round((late_count / n_orders) * 100, 2))

    # Calendar-date comparison shown as secondary reference (since estimated dates are 00:00:00)
    calendar_late_count = int(
        (
            valid_delivered["order_delivered_customer_date"].dt.normalize()
            > valid_delivered["order_estimated_delivery_date"].dt.normalize()
        ).sum()
    )
    calendar_late_pct = float(np.round((calendar_late_count / n_orders) * 100, 2))

    avg_days_early = float(
        (-valid_delivered.loc[valid_delivered["is_on_time"], "delay_vs_estimated_days"]).mean()
    )
    avg_days_late_when_late = float(
        valid_delivered.loc[valid_delivered["is_late"], "delay_vs_estimated_days"].mean()
    )

    logger.subsection("1.1 Core Delivery KPIs")
    logger.log(f"Valid delivered orders analyzed     : {n_orders:,}")
    logger.log(f"Average delivery time (days)        : {avg_delivery_days:.2f} (median: {median_delivery_days:.2f}, std: {std_delivery_days:.2f}, p90: {p90_delivery_days:.2f})")
    logger.log(f"Average estimated time (days)       : {avg_estimated_days:.2f} (median: {median_estimated_days:.2f})")
    logger.log(f"Mean (actual - estimated) (days)    : {avg_delay_days:.2f} (median: {median_delay_days:.2f}; negative = early)")
    logger.log(f"On-time deliveries                  : {on_time_count:,} ({on_time_pct:.2f}%)")
    logger.log(f"Late deliveries                     : {late_count:,} ({late_pct:.2f}%)")
    logger.log(f"Reference (calendar-day late rate)  : {calendar_late_count:,} ({calendar_late_pct:.2f}%)")
    logger.log(f"Avg days early (among on-time)      : {avg_days_early:.2f} days")
    logger.log(f"Avg days late (among late orders)   : {avg_days_late_when_late:.2f} days")

    # 1.2 Monthly delivery performance
    monthly_delivery = (
        valid_delivered.groupby("purchase_month", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            avg_delivery_days=("delivery_time_days", "mean"),
            median_delivery_days=("delivery_time_days", "median"),
            avg_estimated_days=("estimated_time_days", "mean"),
            avg_delay_days=("delay_vs_estimated_days", "mean"),
            late_orders=("is_late", "sum"),
        )
        .sort_values("purchase_month")
    )
    monthly_delivery["late_pct"] = np.round(
        (monthly_delivery["late_orders"] / monthly_delivery["delivered_orders"]) * 100, 2
    )
    monthly_delivery["on_time_pct"] = np.round(100.0 - monthly_delivery["late_pct"], 2)

    logger.subsection("1.2 Monthly Delivery Performance")
    logger.log(
        monthly_delivery.round(
            {
                "avg_delivery_days": 2,
                "median_delivery_days": 2,
                "avg_estimated_days": 2,
                "avg_delay_days": 2,
            }
        ).to_string(index=False)
    )

    # 1.3 State-level delivery performance (1-to-1 join with customers)
    delivered_with_state = valid_delivered.merge(
        customers[["customer_id", "customer_state"]],
        on="customer_id",
        how="left",
    )
    state_delivery = (
        delivered_with_state.groupby("customer_state", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            avg_delivery_days=("delivery_time_days", "mean"),
            median_delivery_days=("delivery_time_days", "median"),
            avg_delay_days=("delay_vs_estimated_days", "mean"),
            late_orders=("is_late", "sum"),
        )
    )
    state_delivery["late_pct"] = np.round(
        (state_delivery["late_orders"] / state_delivery["delivered_orders"]) * 100, 2
    )
    state_delivery["on_time_pct"] = np.round(100.0 - state_delivery["late_pct"], 2)
    state_delivery = state_delivery.sort_values("late_pct", ascending=False).reset_index(drop=True)

    logger.subsection("1.3 States Ranked by Late Delivery Percentage (Highest Delays First)")
    logger.log(
        state_delivery.round(
            {
                "avg_delivery_days": 2,
                "median_delivery_days": 2,
                "avg_delay_days": 2,
            }
        ).to_string(index=False)
    )

    return {
        "avg_delivery_days": avg_delivery_days,
        "median_delivery_days": median_delivery_days,
        "on_time_pct": on_time_pct,
        "late_pct": late_pct,
        "avg_delay_days": avg_delay_days,
        "monthly_delivery": monthly_delivery,
        "state_delivery": state_delivery,
    }


def analyze_customer_satisfaction(
    order_reviews: pd.DataFrame,
    valid_delivered: pd.DataFrame,
    logger: SummaryLogger,
) -> dict[str, pd.DataFrame | float]:
    """Section 2: Review distributions and impact of delivery delays on scores."""
    logger.section("SECTION 2: CUSTOMER SATISFACTION")
    logger.log(
        "Grain (Sections 2.1-2.3): 1 row per review (review_id, order_id) across all reviews, "
        "keeping multiple reviews per order visible."
    )

    total_reviews = len(order_reviews)
    valid_scores = order_reviews["review_score"].dropna()
    avg_review_score = float(valid_scores.mean())
    median_review_score = float(valid_scores.median())

    score_counts = (
        order_reviews["review_score"]
        .value_counts(dropna=False)
        .sort_index()
        .reset_index()
    )
    score_counts.columns = ["review_score", "review_count"]
    score_counts["pct"] = np.round((score_counts["review_count"] / total_reviews) * 100, 2)

    # Sentiment grouping: Positive (4-5), Neutral (3), Negative (1-2)
    positive_cnt = int(valid_scores.isin([4, 5]).sum())
    neutral_cnt = int((valid_scores == 3).sum())
    negative_cnt = int(valid_scores.isin([1, 2]).sum())

    positive_pct = float(np.round((positive_cnt / total_reviews) * 100, 2))
    neutral_pct = float(np.round((neutral_cnt / total_reviews) * 100, 2))
    negative_pct = float(np.round((negative_cnt / total_reviews) * 100, 2))

    logger.subsection("2.1 Overall Review Metrics & Score Distribution")
    logger.log(f"Total reviews (all orders)   : {total_reviews:,}")
    logger.log(f"Unique orders with reviews   : {order_reviews['order_id'].nunique():,}")
    logger.log(f"Average review score         : {avg_review_score:.3f} (median: {median_review_score:.1f})")
    logger.log(f"Positive (4-5 stars)         : {positive_cnt:,} ({positive_pct:.2f}%)")
    logger.log(f"Neutral  (3 stars)           : {neutral_cnt:,} ({neutral_pct:.2f}%)")
    logger.log(f"Negative (1-2 stars)         : {negative_cnt:,} ({negative_pct:.2f}%)")
    logger.log("\nRating counts (1 to 5):")
    logger.log(score_counts.to_string(index=False))

    # 2.2 Join reviews to valid delivered orders (keeping multi-reviews visible)
    logger.subsection("2.2 On-Time vs Late Delivery Review Comparison")
    logger.log(
        "Grain: 1 row per review joined to valid delivered orders (order_id). "
        "Note: reviews for undelivered or invalid-date-sequence orders are excluded from timeliness comparison."
    )

    reviews_delivered = order_reviews.merge(
        valid_delivered[
            [
                "order_id",
                "delivery_time_days",
                "delay_vs_estimated_days",
                "is_late",
                "is_on_time",
            ]
        ],
        on="order_id",
        how="inner",
    )
    reviews_delivered["delivery_status"] = np.where(
        reviews_delivered["is_late"], "Late", "On-Time"
    )

    excluded_reviews = total_reviews - len(reviews_delivered)
    logger.log(f"Reviews linked to valid delivered orders : {len(reviews_delivered):,}")
    logger.log(f"Reviews excluded (non-delivered/invalid) : {excluded_reviews:,}")

    timeliness_reviews = (
        reviews_delivered.groupby("delivery_status", as_index=False)
        .agg(
            review_count=("review_id", "count"),
            avg_review_score=("review_score", "mean"),
            median_review_score=("review_score", "median"),
            std_review_score=("review_score", "std"),
            positive_pct=("review_score", lambda s: np.round(s.isin([4, 5]).mean() * 100, 2)),
            neutral_pct=("review_score", lambda s: np.round((s == 3).mean() * 100, 2)),
            negative_pct=("review_score", lambda s: np.round(s.isin([1, 2]).mean() * 100, 2)),
        )
    )
    logger.log(timeliness_reviews.round(3).to_string(index=False))

    # 2.3 Correlation and binned relationship between delivery delay and review score
    logger.subsection("2.3 Delivery Delay vs Review Score Relationship")
    pearson_delay = float(
        reviews_delivered["delay_vs_estimated_days"].corr(
            reviews_delivered["review_score"], method="pearson"
        )
    )
    spearman_delay = float(
        reviews_delivered["delay_vs_estimated_days"].corr(
            reviews_delivered["review_score"], method="spearman"
        )
    )
    pearson_duration = float(
        reviews_delivered["delivery_time_days"].corr(
            reviews_delivered["review_score"], method="pearson"
        )
    )
    spearman_duration = float(
        reviews_delivered["delivery_time_days"].corr(
            reviews_delivered["review_score"], method="spearman"
        )
    )

    logger.log(
        f"Correlation (delay_vs_estimated_days vs review_score): "
        f"Pearson={pearson_delay:.4f}, Spearman={spearman_delay:.4f}"
    )
    logger.log(
        f"Correlation (delivery_time_days vs review_score)     : "
        f"Pearson={pearson_duration:.4f}, Spearman={spearman_duration:.4f}"
    )

    delay_bins = [-np.inf, -7.0, -1.0, 0.0, 3.0, 7.0, 14.0, np.inf]
    delay_labels = [
        "Early (>7d early)",
        "Early (1-7d early)",
        "On-Time (<=1d early)",
        "Late (0-3d)",
        "Late (3-7d)",
        "Late (7-14d)",
        "Late (>14d)",
    ]
    reviews_delivered["delay_bucket"] = pd.cut(
        reviews_delivered["delay_vs_estimated_days"],
        bins=delay_bins,
        labels=delay_labels,
        right=True,
    )
    delay_bucket_summary = (
        reviews_delivered.groupby("delay_bucket", observed=False, as_index=False)
        .agg(
            review_count=("review_id", "count"),
            avg_review_score=("review_score", "mean"),
            negative_pct=("review_score", lambda s: np.round(s.isin([1, 2]).mean() * 100, 2)),
            positive_pct=("review_score", lambda s: np.round(s.isin([4, 5]).mean() * 100, 2)),
        )
    )
    logger.log("\nReview scores by delivery timeliness bucket:")
    logger.log(delay_bucket_summary.round({"avg_review_score": 3}).to_string(index=False))

    return {
        "avg_review_score": avg_review_score,
        "positive_pct": positive_pct,
        "neutral_pct": neutral_pct,
        "negative_pct": negative_pct,
        "score_counts": score_counts,
        "timeliness_reviews": timeliness_reviews,
        "delay_bucket_summary": delay_bucket_summary,
        "pearson_delay": pearson_delay,
    }


def analyze_sales_and_products(
    orders: pd.DataFrame,
    order_items: pd.DataFrame,
    order_payments: pd.DataFrame,
    products: pd.DataFrame,
    category_translation: pd.DataFrame,
    logger: SummaryLogger,
) -> dict[str, pd.DataFrame | float | int]:
    """Section 3: Revenue, orders, AOV, product categories, and payment methods."""
    logger.section("SECTION 3: SALES AND PRODUCT ANALYSIS")

    # Aggregate payments to order level BEFORE joining to orders to prevent double counting
    order_payment_totals = (
        order_payments.groupby("order_id", as_index=False)
        .agg(
            order_payment_total=("payment_value", "sum"),
            payment_tx_count=("payment_sequential", "count"),
        )
    )
    orders_with_payments = orders.merge(order_payment_totals, on="order_id", how="left")
    orders_with_payments["purchase_month"] = (
        orders_with_payments["order_purchase_timestamp"].dt.to_period("M").astype(str)
    )

    total_orders = len(orders)
    orders_with_payment_count = int(orders_with_payments["order_payment_total"].notna().sum())
    orders_without_payment_count = total_orders - orders_with_payment_count
    total_payment_revenue = float(orders_with_payments["order_payment_total"].sum())

    delivered_payment_revenue = float(
        orders_with_payments.loc[
            orders_with_payments["order_status"] == "delivered", "order_payment_total"
        ].sum()
    )

    aov_mean = float(orders_with_payments["order_payment_total"].mean())
    aov_median = float(orders_with_payments["order_payment_total"].median())
    aov_std = float(orders_with_payments["order_payment_total"].std())
    delivered_aov = float(
        orders_with_payments.loc[
            orders_with_payments["order_status"] == "delivered", "order_payment_total"
        ].mean()
    )

    logger.subsection("3.1 Order-Level Revenue & AOV (Grain: 1 row per order_id)")
    logger.log(f"Total orders (all statuses)                : {total_orders:,}")
    logger.log(f"Orders with payment records                : {orders_with_payment_count:,}")
    logger.log(f"Orders missing payment records (NULL)      : {orders_without_payment_count:,}")
    logger.log(f"Total payment revenue (all orders)         : R$ {total_payment_revenue:,.2f}")
    logger.log(f"Total payment revenue (delivered orders)   : R$ {delivered_payment_revenue:,.2f}")
    logger.log(
        f"Average Order Value (AOV, all paid orders) : R$ {aov_mean:,.2f} "
        f"(median: R$ {aov_median:,.2f}, std: R$ {aov_std:,.2f})"
    )
    logger.log(f"Average Order Value (delivered orders)     : R$ {delivered_aov:,.2f}")

    # Monthly revenue trend (grain: 1 row per order_id aggregated to month)
    monthly_revenue = (
        orders_with_payments.groupby("purchase_month", as_index=False)
        .agg(
            total_orders=("order_id", "count"),
            paid_orders=("order_payment_total", "count"),
            total_revenue=("order_payment_total", "sum"),
            avg_order_value=("order_payment_total", "mean"),
        )
        .sort_values("purchase_month")
    )
    logger.subsection("3.2 Monthly Revenue Trend (Grain: order-level payments by purchase month)")
    logger.log(monthly_revenue.round({"total_revenue": 2, "avg_order_value": 2}).to_string(index=False))

    # Product category analysis (grain: 1 row per order item)
    items_enriched = (
        order_items.merge(
            products[["product_id", "product_category_name"]],
            on="product_id",
            how="left",
        )
        .merge(
            category_translation,
            on="product_category_name",
            how="left",
        )
    )
    items_enriched["category_english"] = (
        items_enriched["product_category_name_english"]
        .fillna(items_enriched["product_category_name"])
        .fillna("unknown")
    )
    items_enriched["gross_item_value"] = (
        items_enriched["price"] + items_enriched["freight_value"]
    )

    category_stats = (
        items_enriched.groupby("category_english", as_index=False)
        .agg(
            order_item_count=("order_item_id", "count"),
            distinct_orders=("order_id", "nunique"),
            item_sales_revenue=("price", "sum"),
            freight_revenue=("freight_value", "sum"),
            gross_item_revenue=("gross_item_value", "sum"),
            avg_item_price=("price", "mean"),
        )
    )

    top10_cat_revenue = (
        category_stats.sort_values("item_sales_revenue", ascending=False)
        .head(10)
        .reset_index(drop=True)
    )
    top10_cat_volume = (
        category_stats.sort_values("order_item_count", ascending=False)
        .head(10)
        .reset_index(drop=True)
    )

    logger.subsection("3.3 Top 10 Product Categories by Revenue (Grain: 1 row per order item)")
    logger.log(
        top10_cat_revenue.round(
            {
                "item_sales_revenue": 2,
                "freight_revenue": 2,
                "gross_item_revenue": 2,
                "avg_item_price": 2,
            }
        ).to_string(index=False)
    )

    logger.subsection("3.4 Top 10 Product Categories by Order-Item Count (Grain: 1 row per order item)")
    logger.log(
        top10_cat_volume.round(
            {
                "item_sales_revenue": 2,
                "freight_revenue": 2,
                "gross_item_revenue": 2,
                "avg_item_price": 2,
            }
        ).to_string(index=False)
    )

    # Payment methods analysis (grain: 1 row per payment transaction)
    total_tx = len(order_payments)
    payment_method_stats = (
        order_payments.groupby("payment_type", as_index=False)
        .agg(
            transaction_count=("payment_sequential", "count"),
            distinct_orders=("order_id", "nunique"),
            total_payment_value=("payment_value", "sum"),
            avg_payment_value=("payment_value", "mean"),
            avg_installments=("payment_installments", "mean"),
        )
        .sort_values("total_payment_value", ascending=False)
        .reset_index(drop=True)
    )
    payment_method_stats["tx_pct"] = np.round(
        (payment_method_stats["transaction_count"] / total_tx) * 100, 2
    )
    payment_method_stats["revenue_pct"] = np.round(
        (payment_method_stats["total_payment_value"] / total_payment_revenue) * 100, 2
    )

    logger.subsection("3.5 Payment Methods Analysis (Grain: 1 row per payment transaction)")
    logger.log(
        payment_method_stats.round(
            {
                "total_payment_value": 2,
                "avg_payment_value": 2,
                "avg_installments": 2,
            }
        ).to_string(index=False)
    )

    return {
        "total_payment_revenue": total_payment_revenue,
        "delivered_payment_revenue": delivered_payment_revenue,
        "total_orders": total_orders,
        "aov_mean": aov_mean,
        "aov_median": aov_median,
        "monthly_revenue": monthly_revenue,
        "top10_cat_revenue": top10_cat_revenue,
        "top10_cat_volume": top10_cat_volume,
        "payment_method_stats": payment_method_stats,
        "orders_with_payments": orders_with_payments,
    }


def analyze_sellers(
    order_items: pd.DataFrame,
    sellers: pd.DataFrame,
    valid_delivered: pd.DataFrame,
    order_reviews: pd.DataFrame,
    logger: SummaryLogger,
) -> dict[str, pd.DataFrame]:
    """Section 4: Seller sales, order volume, late-delivery rates, and reviews."""
    logger.section("SECTION 4: SELLER PERFORMANCE")

    # 4.1 Item-level seller revenue & distinct order volume
    seller_sales = (
        order_items.groupby("seller_id", as_index=False)
        .agg(
            item_sales_revenue=("price", "sum"),
            freight_revenue=("freight_value", "sum"),
            item_count=("order_item_id", "count"),
            order_volume=("order_id", "nunique"),
        )
    )
    seller_sales["gross_item_revenue"] = (
        seller_sales["item_sales_revenue"] + seller_sales["freight_revenue"]
    )
    seller_sales = seller_sales.merge(
        sellers[["seller_id", "seller_city", "seller_state"]],
        on="seller_id",
        how="left",
    )

    # 4.2 Seller late-delivery % at distinct (seller_id, order_id) grain
    # Deduplicating items to (seller_id, order_id) prevents multi-item orders from over-weighting
    seller_orders = order_items[["seller_id", "order_id"]].drop_duplicates()
    seller_delivered = seller_orders.merge(
        valid_delivered[["order_id", "is_late", "delivery_time_days"]],
        on="order_id",
        how="inner",
    )
    seller_delivery_stats = (
        seller_delivered.groupby("seller_id", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            late_orders=("is_late", "sum"),
            avg_delivery_days=("delivery_time_days", "mean"),
        )
    )
    seller_delivery_stats["late_delivery_pct"] = np.round(
        (seller_delivery_stats["late_orders"] / seller_delivery_stats["delivered_orders"]) * 100,
        2,
    )

    # 4.3 Seller reviews: join distinct (seller_id, order_id) to order-level item set,
    # keeping multiple reviews visible at (seller_id, order_id, review_id) grain
    seller_reviews_joined = seller_orders.merge(
        order_reviews[["order_id", "review_id", "review_score"]],
        on="order_id",
        how="inner",
    )
    seller_review_stats = (
        seller_reviews_joined.groupby("seller_id", as_index=False)
        .agg(
            review_count=("review_id", "count"),
            reviewed_orders=("order_id", "nunique"),
            avg_review_score=("review_score", "mean"),
        )
    )

    seller_summary = (
        seller_sales.merge(seller_delivery_stats, on="seller_id", how="left")
        .merge(seller_review_stats, on="seller_id", how="left")
    )

    top10_sellers_revenue = (
        seller_summary.sort_values("item_sales_revenue", ascending=False)
        .head(10)
        .reset_index(drop=True)
    )

    logger.subsection("4.1 Seller Summary & Order Volume Distribution (Grain: 1 row per seller_id)")
    logger.log(f"Total sellers                                : {len(seller_summary):,}")
    logger.log(
        f"Order volume per seller (min/median/mean/max): "
        f"{int(seller_summary['order_volume'].min())} / "
        f"{seller_summary['order_volume'].median():.1f} / "
        f"{seller_summary['order_volume'].mean():.2f} / "
        f"{int(seller_summary['order_volume'].max()):,}"
    )
    logger.log(
        f"Sellers with >=1 valid delivered order       : "
        f"{int(seller_summary['delivered_orders'].notna().sum()):,}"
    )
    logger.log(
        f"Sellers with >=1 customer review             : "
        f"{int(seller_summary['review_count'].notna().sum()):,}"
    )

    logger.subsection("4.2 Top 10 Sellers by Item Sales Revenue")
    display_cols = [
        "seller_id",
        "seller_state",
        "item_sales_revenue",
        "item_count",
        "order_volume",
        "delivered_orders",
        "late_delivery_pct",
        "review_count",
        "avg_review_score",
    ]
    logger.log(
        top10_sellers_revenue[display_cols]
        .round({"item_sales_revenue": 2, "avg_review_score": 3})
        .to_string(index=False)
    )

    # Active sellers (>=30 delivered orders) highest/lowest late delivery and review scores
    active_sellers = seller_summary[seller_summary["delivered_orders"] >= 30].copy()
    logger.subsection("4.3 Active Sellers (>=30 Delivered Orders) - Highest Late Delivery % (Top 10)")
    logger.log(
        active_sellers.sort_values("late_delivery_pct", ascending=False)
        .head(10)[display_cols]
        .round({"item_sales_revenue": 2, "avg_review_score": 3})
        .to_string(index=False)
    )

    return {
        "seller_summary": seller_summary,
        "top10_sellers_revenue": top10_sellers_revenue,
    }


def analyze_regional(
    orders_with_payments: pd.DataFrame,
    customers: pd.DataFrame,
    state_delivery: pd.DataFrame,
    logger: SummaryLogger,
) -> dict[str, pd.DataFrame]:
    """Section 5: Customer orders, revenue, and delivery performance by state."""
    logger.section("SECTION 5: REGIONAL ANALYSIS")
    logger.log("Grain: 1 row per customer_state (aggregated from order-level table).")

    orders_geo = orders_with_payments.merge(
        customers[["customer_id", "customer_unique_id", "customer_state"]],
        on="customer_id",
        how="left",
    )

    total_orders = len(orders_geo)
    total_revenue = float(orders_geo["order_payment_total"].sum())

    regional = (
        orders_geo.groupby("customer_state", as_index=False)
        .agg(
            total_orders=("order_id", "count"),
            unique_customers=("customer_unique_id", "nunique"),
            paid_orders=("order_payment_total", "count"),
            total_revenue=("order_payment_total", "sum"),
            avg_order_value=("order_payment_total", "mean"),
        )
    )
    regional["orders_pct"] = np.round((regional["total_orders"] / total_orders) * 100, 2)
    regional["revenue_pct"] = np.round((regional["total_revenue"] / total_revenue) * 100, 2)

    regional = regional.merge(state_delivery, on="customer_state", how="left")
    regional = regional.sort_values("total_orders", ascending=False).reset_index(drop=True)

    logger.subsection("5.1 All Customer States (Orders, Revenue, and Delivery Performance)")
    logger.log(
        regional.round(
            {
                "total_revenue": 2,
                "avg_order_value": 2,
                "avg_delivery_days": 2,
                "median_delivery_days": 2,
                "avg_delay_days": 2,
            }
        ).to_string(index=False)
    )

    top10_states = regional.head(10).copy()
    logger.subsection("5.2 Top 10 States by Order Volume")
    logger.log(
        f"Top 10 states share of total orders : {top10_states['orders_pct'].sum():.2f}%"
    )
    logger.log(
        f"Top 10 states share of total revenue: {top10_states['revenue_pct'].sum():.2f}%"
    )
    logger.log(
        top10_states[
            [
                "customer_state",
                "total_orders",
                "orders_pct",
                "total_revenue",
                "revenue_pct",
                "avg_order_value",
                "avg_delivery_days",
                "late_pct",
            ]
        ]
        .round({"total_revenue": 2, "avg_order_value": 2, "avg_delivery_days": 2})
        .to_string(index=False)
    )

    return {"regional": regional, "top10_states": top10_states}


def generate_visualizations(
    figures_dir: Path,
    valid_delivered: pd.DataFrame,
    delivery_res: dict,
    satisfaction_res: dict,
    sales_res: dict,
    seller_res: dict,
) -> list[Path]:
    """Create and save Matplotlib/Seaborn PNGs and Plotly HTML charts."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", context="notebook")
    saved_files: list[Path] = []

    # ------------------------------------------------------------------
    # 1. Monthly Revenue Trend (PNG + HTML)
    # ------------------------------------------------------------------
    monthly_rev = sales_res["monthly_revenue"].copy()
    fig, ax1 = plt.subplots(figsize=(13, 6))
    ax2 = ax1.twinx()

    ax2.bar(
        monthly_rev["purchase_month"],
        monthly_rev["total_orders"],
        color="#a6cee3",
        alpha=0.55,
        label="Order Count",
    )
    ax1.plot(
        monthly_rev["purchase_month"],
        monthly_rev["total_revenue"],
        color="#1f78b4",
        marker="o",
        linewidth=2.5,
        label="Total Payment Revenue (R$)",
    )
    ax1.set_title("Monthly Payment Revenue Trend & Order Volume", fontsize=14, fontweight="bold", pad=12)
    ax1.set_xlabel("Purchase Month", fontsize=11)
    ax1.set_ylabel("Total Payment Revenue (R$)", fontsize=11, color="#1f78b4")
    ax2.set_ylabel("Total Orders", fontsize=11, color="#4f81bd")
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"R$ {x:,.0f}"))
    ax1.tick_params(axis="x", rotation=45)
    ax2.grid(False)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")
    fig.tight_layout()
    p1 = figures_dir / "01_monthly_revenue_trend.png"
    fig.savefig(p1, dpi=200, bbox_inches="tight")
    plt.close(fig)
    saved_files.append(p1)

    fig_pl1 = make_subplots(specs=[[{"secondary_y": True}]])
    fig_pl1.add_trace(
        go.Bar(
            x=monthly_rev["purchase_month"],
            y=monthly_rev["total_orders"],
            name="Order Count",
            marker_color="rgba(166, 206, 227, 0.7)",
        ),
        secondary_y=True,
    )
    fig_pl1.add_trace(
        go.Scatter(
            x=monthly_rev["purchase_month"],
            y=monthly_rev["total_revenue"],
            name="Total Revenue (R$)",
            mode="lines+markers",
            line=dict(color="#1f78b4", width=3),
        ),
        secondary_y=False,
    )
    fig_pl1.update_layout(
        title="Monthly Payment Revenue Trend & Order Volume",
        xaxis_title="Purchase Month",
        template="plotly_white",
    )
    fig_pl1.update_yaxes(title_text="Total Payment Revenue (R$)", secondary_y=False)
    fig_pl1.update_yaxes(title_text="Order Count", secondary_y=True)
    h1 = figures_dir / "01_monthly_revenue_trend.html"
    fig_pl1.write_html(h1)
    saved_files.append(h1)

    # ------------------------------------------------------------------
    # 2. Delivery Performance Distribution (PNG + HTML)
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    # Cap visualization x-axis at 99th percentile for readability while noting full range
    p99_del = float(valid_delivered["delivery_time_days"].quantile(0.99))
    sns.histplot(
        valid_delivered.loc[valid_delivered["delivery_time_days"] <= p99_del, "delivery_time_days"],
        bins=40,
        kde=True,
        color="#2b8cbe",
        ax=axes[0],
    )
    axes[0].axvline(
        delivery_res["avg_delivery_days"],
        color="#d95f02",
        linestyle="--",
        linewidth=2,
        label=f"Mean: {delivery_res['avg_delivery_days']:.2f}d",
    )
    axes[0].axvline(
        delivery_res["median_delivery_days"],
        color="#1b9e77",
        linestyle=":",
        linewidth=2,
        label=f"Median: {delivery_res['median_delivery_days']:.2f}d",
    )
    axes[0].set_title(f"Delivery Time Distribution (<= p99: {p99_del:.1f} days)", fontweight="bold")
    axes[0].set_xlabel("Actual Delivery Time (Days)")
    axes[0].set_ylabel("Order Count")
    axes[0].legend()

    timeliness_counts = pd.DataFrame(
        {
            "Status": ["On-Time", "Late"],
            "Percentage": [delivery_res["on_time_pct"], delivery_res["late_pct"]],
        }
    )
    sns.barplot(
        data=timeliness_counts,
        x="Status",
        y="Percentage",
        hue="Status",
        palette={"On-Time": "#2ca25f", "Late": "#de2d26"},
        legend=False,
        ax=axes[1],
    )
    for bar, pct in zip(axes[1].patches, timeliness_counts["Percentage"]):
        axes[1].text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.2,
            f"{pct:.2f}%",
            ha="center",
            fontweight="bold",
        )
    axes[1].set_ylim(0, 105)
    axes[1].set_title("On-Time vs Late Delivery Share", fontweight="bold")
    axes[1].set_xlabel("Delivery Timeliness")
    axes[1].set_ylabel("Percentage of Valid Delivered Orders (%)")

    fig.suptitle("Delivery Performance Overview", fontsize=14, fontweight="bold", y=1.02)
    fig.tight_layout()
    p2 = figures_dir / "02_delivery_performance_distribution.png"
    fig.savefig(p2, dpi=200, bbox_inches="tight")
    plt.close(fig)
    saved_files.append(p2)

    fig_pl2 = px.histogram(
        valid_delivered.loc[valid_delivered["delivery_time_days"] <= p99_del],
        x="delivery_time_days",
        color=np.where(
            valid_delivered.loc[valid_delivered["delivery_time_days"] <= p99_del, "is_late"],
            "Late",
            "On-Time",
        ),
        nbins=45,
        title=f"Delivery Time Distribution by Timeliness (<= p99: {p99_del:.1f} days)",
        labels={"delivery_time_days": "Delivery Time (Days)", "color": "Status"},
        color_discrete_map={"On-Time": "#2ca25f", "Late": "#de2d26"},
        template="plotly_white",
    )
    h2 = figures_dir / "02_delivery_performance_distribution.html"
    fig_pl2.write_html(h2)
    saved_files.append(h2)

    # ------------------------------------------------------------------
    # 3. Review Score Distribution (PNG + HTML)
    # ------------------------------------------------------------------
    score_df = satisfaction_res["score_counts"].copy()
    score_df["review_score_str"] = score_df["review_score"].astype(str)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    palette_scores = ["#d73027", "#fc8d59", "#fee08b", "#91cf60", "#1a9850"]
    sns.barplot(
        data=score_df,
        x="review_score_str",
        y="review_count",
        hue="review_score_str",
        palette=palette_scores,
        legend=False,
        ax=axes[0],
    )
    for bar, (_, row) in zip(axes[0].patches, score_df.iterrows()):
        axes[0].text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 800,
            f"{int(row['review_count']):,}\n({row['pct']:.1f}%)",
            ha="center",
            fontsize=9,
        )
    axes[0].set_ylim(0, score_df["review_count"].max() * 1.16)
    axes[0].set_title("Customer Review Score Distribution (1 to 5)", fontweight="bold")
    axes[0].set_xlabel("Review Score")
    axes[0].set_ylabel("Number of Reviews")

    timeliness_rev = satisfaction_res["timeliness_reviews"].copy()
    sns.barplot(
        data=timeliness_rev,
        x="delivery_status",
        y="avg_review_score",
        hue="delivery_status",
        palette={"On-Time": "#2ca25f", "Late": "#de2d26"},
        legend=False,
        ax=axes[1],
    )
    for bar, val in zip(axes[1].patches, timeliness_rev["avg_review_score"]):
        axes[1].text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.1,
            f"{val:.2f}",
            ha="center",
            fontweight="bold",
        )
    axes[1].set_ylim(0, 5.2)
    axes[1].set_title("Average Review Score: On-Time vs Late Deliveries", fontweight="bold")
    axes[1].set_xlabel("Delivery Timeliness")
    axes[1].set_ylabel("Average Review Score (1-5)")

    fig.suptitle("Customer Satisfaction & Timeliness Impact", fontsize=14, fontweight="bold", y=1.02)
    fig.tight_layout()
    p3 = figures_dir / "03_review_score_distribution.png"
    fig.savefig(p3, dpi=200, bbox_inches="tight")
    plt.close(fig)
    saved_files.append(p3)

    fig_pl3 = px.bar(
        score_df,
        x="review_score_str",
        y="review_count",
        text=score_df["pct"].apply(lambda x: f"{x:.1f}%"),
        color="review_score_str",
        color_discrete_sequence=palette_scores,
        title="Customer Review Score Distribution (1 to 5)",
        labels={"review_score_str": "Review Score", "review_count": "Number of Reviews"},
        template="plotly_white",
    )
    h3 = figures_dir / "03_review_score_distribution.html"
    fig_pl3.write_html(h3)
    saved_files.append(h3)

    # ------------------------------------------------------------------
    # 4. Revenue by Product Category (Top 10) (PNG + HTML)
    # ------------------------------------------------------------------
    top_cat = sales_res["top10_cat_revenue"].sort_values("item_sales_revenue", ascending=True)
    fig, ax = plt.subplots(figsize=(12, 6))
    sns.barplot(
        data=top_cat,
        y="category_english",
        x="item_sales_revenue",
        color="#3182bd",
        ax=ax,
    )
    for bar, val in zip(ax.patches, top_cat["item_sales_revenue"]):
        ax.text(
            val + top_cat["item_sales_revenue"].max() * 0.01,
            bar.get_y() + bar.get_height() / 2,
            f"R$ {val:,.0f}",
            va="center",
            fontsize=9,
        )
    ax.set_xlim(0, top_cat["item_sales_revenue"].max() * 1.18)
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"R$ {x/1e6:.1f}M"))
    ax.set_title("Top 10 Product Categories by Item Sales Revenue", fontsize=14, fontweight="bold")
    ax.set_xlabel("Item Sales Revenue (R$)")
    ax.set_ylabel("Product Category (English)")
    fig.tight_layout()
    p4 = figures_dir / "04_revenue_by_product_category.png"
    fig.savefig(p4, dpi=200, bbox_inches="tight")
    plt.close(fig)
    saved_files.append(p4)

    fig_pl4 = px.bar(
        top_cat,
        x="item_sales_revenue",
        y="category_english",
        orientation="h",
        title="Top 10 Product Categories by Item Sales Revenue",
        labels={"item_sales_revenue": "Item Sales Revenue (R$)", "category_english": "Category"},
        template="plotly_white",
    )
    h4 = figures_dir / "04_revenue_by_product_category.html"
    fig_pl4.write_html(h4)
    saved_files.append(h4)

    # ------------------------------------------------------------------
    # 5. Late Delivery Percentage by State (PNG + HTML)
    # ------------------------------------------------------------------
    state_del = delivery_res["state_delivery"].sort_values("late_pct", ascending=True)
    fig, ax = plt.subplots(figsize=(12, 8.5))
    colors_state = [
        "#de2d26" if val >= delivery_res["late_pct"] else "#3182bd"
        for val in state_del["late_pct"]
    ]
    bars = ax.barh(state_del["customer_state"], state_del["late_pct"], color=colors_state)
    ax.axvline(
        delivery_res["late_pct"],
        color="#333333",
        linestyle="--",
        linewidth=1.5,
        label=f"National Avg: {delivery_res['late_pct']:.2f}%",
    )
    for bar, (_, row) in zip(bars, state_del.iterrows()):
        ax.text(
            bar.get_width() + 0.3,
            bar.get_y() + bar.get_height() / 2,
            f"{row['late_pct']:.1f}% (n={int(row['delivered_orders']):,})",
            va="center",
            fontsize=8.5,
        )
    ax.set_xlim(0, state_del["late_pct"].max() * 1.24)
    ax.set_title("Late Delivery Percentage by Customer State", fontsize=14, fontweight="bold")
    ax.set_xlabel("Late Delivery Percentage (%)")
    ax.set_ylabel("Customer State")
    ax.legend(loc="lower right")
    fig.tight_layout()
    p5 = figures_dir / "05_late_delivery_by_state.png"
    fig.savefig(p5, dpi=200, bbox_inches="tight")
    plt.close(fig)
    saved_files.append(p5)

    fig_pl5 = px.bar(
        state_del,
        x="late_pct",
        y="customer_state",
        orientation="h",
        hover_data=["delivered_orders", "avg_delivery_days", "avg_delay_days"],
        title="Late Delivery Percentage by Customer State",
        labels={"late_pct": "Late Delivery (%)", "customer_state": "State"},
        template="plotly_white",
    )
    h5 = figures_dir / "05_late_delivery_by_state.html"
    fig_pl5.write_html(h5)
    saved_files.append(h5)

    # ------------------------------------------------------------------
    # 6. Top 10 Sellers by Item Sales Revenue (PNG + HTML)
    # ------------------------------------------------------------------
    top_sellers = seller_res["top10_sellers_revenue"].copy()
    top_sellers["seller_label"] = (
        top_sellers["seller_id"].str.slice(0, 8) + "... (" + top_sellers["seller_state"] + ")"
    )
    top_sellers_plot = top_sellers.sort_values("item_sales_revenue", ascending=True)

    fig, ax = plt.subplots(figsize=(12, 6))
    sns.barplot(
        data=top_sellers_plot,
        y="seller_label",
        x="item_sales_revenue",
        color="#2c7fb8",
        ax=ax,
    )
    for bar, (_, row) in zip(ax.patches, top_sellers_plot.iterrows()):
        ax.text(
            bar.get_width() + top_sellers_plot["item_sales_revenue"].max() * 0.01,
            bar.get_y() + bar.get_height() / 2,
            f"R$ {row['item_sales_revenue']:,.0f} | {int(row['order_volume']):,} orders | score {row['avg_review_score']:.2f}",
            va="center",
            fontsize=8.5,
        )
    ax.set_xlim(0, top_sellers_plot["item_sales_revenue"].max() * 1.38)
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"R$ {x:,.0f}"))
    ax.set_title("Top 10 Sellers by Item Sales Revenue", fontsize=14, fontweight="bold")
    ax.set_xlabel("Item Sales Revenue (R$)")
    ax.set_ylabel("Seller ID (Truncated) & State")
    fig.tight_layout()
    p6 = figures_dir / "06_top_10_sellers.png"
    fig.savefig(p6, dpi=200, bbox_inches="tight")
    plt.close(fig)
    saved_files.append(p6)

    fig_pl6 = px.bar(
        top_sellers_plot,
        x="item_sales_revenue",
        y="seller_label",
        orientation="h",
        hover_data=["seller_id", "order_volume", "late_delivery_pct", "avg_review_score"],
        title="Top 10 Sellers by Item Sales Revenue",
        labels={"item_sales_revenue": "Item Sales Revenue (R$)", "seller_label": "Seller"},
        template="plotly_white",
    )
    h6 = figures_dir / "06_top_10_sellers.html"
    fig_pl6.write_html(h6)
    saved_files.append(h6)

    # ------------------------------------------------------------------
    # 7. Payment Method Distribution (PNG + HTML)
    # ------------------------------------------------------------------
    pay_df = sales_res["payment_method_stats"].copy()
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    sns.barplot(
        data=pay_df,
        x="payment_type",
        y="tx_pct",
        hue="payment_type",
        palette="Set2",
        legend=False,
        ax=axes[0],
    )
    for bar, (_, row) in zip(axes[0].patches, pay_df.iterrows()):
        axes[0].text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.0,
            f"{row['tx_pct']:.2f}%\n({int(row['transaction_count']):,})",
            ha="center",
            fontsize=9,
        )
    axes[0].set_ylim(0, pay_df["tx_pct"].max() * 1.18)
    axes[0].set_title("Share of Payment Transactions (%)", fontweight="bold")
    axes[0].set_xlabel("Payment Method")
    axes[0].set_ylabel("Share of Transactions (%)")

    sns.barplot(
        data=pay_df,
        x="payment_type",
        y="revenue_pct",
        hue="payment_type",
        palette="Set2",
        legend=False,
        ax=axes[1],
    )
    for bar, (_, row) in zip(axes[1].patches, pay_df.iterrows()):
        axes[1].text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.0,
            f"{row['revenue_pct']:.2f}%\n(R$ {row['total_payment_value']/1e6:.2f}M)",
            ha="center",
            fontsize=9,
        )
    axes[1].set_ylim(0, pay_df["revenue_pct"].max() * 1.18)
    axes[1].set_title("Share of Total Payment Revenue (%)", fontweight="bold")
    axes[1].set_xlabel("Payment Method")
    axes[1].set_ylabel("Share of Revenue (%)")

    fig.suptitle("Payment Method Distribution", fontsize=14, fontweight="bold", y=1.02)
    fig.tight_layout()
    p7 = figures_dir / "07_payment_method_distribution.png"
    fig.savefig(p7, dpi=200, bbox_inches="tight")
    plt.close(fig)
    saved_files.append(p7)

    fig_pl7 = px.bar(
        pay_df,
        x="payment_type",
        y="total_payment_value",
        text=pay_df["revenue_pct"].apply(lambda x: f"{x:.2f}%"),
        color="payment_type",
        title="Payment Method Distribution by Revenue",
        labels={"payment_type": "Payment Method", "total_payment_value": "Total Revenue (R$)"},
        template="plotly_white",
    )
    h7 = figures_dir / "07_payment_method_distribution.html"
    fig_pl7.write_html(h7)
    saved_files.append(h7)

    return saved_files


def main() -> None:
    """Run complete Phase 4 EDA pipeline and save numerical summary & charts."""
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 160)

    project_root = get_project_root()
    processed_dir = project_root / "data" / "processed"
    figures_dir = project_root / "reports" / "figures"
    summary_path = project_root / "reports" / "eda_summary.txt"

    logger = SummaryLogger()
    logger.log("E-Commerce Delivery & Customer Experience Analytics")
    logger.log("Phase 4: Exploratory Data Analysis (EDA) Summary")

    datasets = load_processed_datasets(processed_dir)
    valid_delivered = build_valid_delivered_orders(datasets["orders"], logger)

    delivery_res = analyze_delivery_performance(
        valid_delivered, datasets["customers"], logger
    )
    satisfaction_res = analyze_customer_satisfaction(
        datasets["order_reviews"], valid_delivered, logger
    )
    sales_res = analyze_sales_and_products(
        datasets["orders"],
        datasets["order_items"],
        datasets["order_payments"],
        datasets["products"],
        datasets["category_translation"],
        logger,
    )
    seller_res = analyze_sellers(
        datasets["order_items"],
        datasets["sellers"],
        valid_delivered,
        datasets["order_reviews"],
        logger,
    )
    regional_res = analyze_regional(
        sales_res["orders_with_payments"],
        datasets["customers"],
        delivery_res["state_delivery"],
        logger,
    )

    saved_charts = generate_visualizations(
        figures_dir,
        valid_delivered,
        delivery_res,
        satisfaction_res,
        sales_res,
        seller_res,
    )

    logger.section("KEY EXECUTIVE HIGHLIGHTS")
    logger.log(
        f"1. Delivery: Avg delivery time = {delivery_res['avg_delivery_days']:.2f} days | "
        f"On-time = {delivery_res['on_time_pct']:.2f}% | Late = {delivery_res['late_pct']:.2f}%"
    )
    logger.log(
        f"2. Satisfaction: Avg score = {satisfaction_res['avg_review_score']:.3f} | "
        f"Positive = {satisfaction_res['positive_pct']:.2f}% | "
        f"Negative = {satisfaction_res['negative_pct']:.2f}% | "
        f"Delay-Score Corr (Pearson) = {satisfaction_res['pearson_delay']:.4f}"
    )
    logger.log(
        f"3. Sales: Total payment revenue = R$ {sales_res['total_payment_revenue']:,.2f} across "
        f"{sales_res['total_orders']:,} orders | AOV = R$ {sales_res['aov_mean']:,.2f}"
    )
    top_cat_name = sales_res["top10_cat_revenue"].iloc[0]["category_english"]
    top_cat_rev = sales_res["top10_cat_revenue"].iloc[0]["item_sales_revenue"]
    logger.log(f"4. Top Product Category: {top_cat_name} (R$ {top_cat_rev:,.2f})")
    top_state = regional_res["top10_states"].iloc[0]
    logger.log(
        f"5. Top Customer State: {top_state['customer_state']} "
        f"({int(top_state['total_orders']):,} orders, {top_state['orders_pct']:.2f}%)"
    )
    logger.log(f"6. Generated {len(saved_charts)} chart files in {figures_dir.relative_to(project_root)}")

    logger.save(summary_path)
    print(f"\nEDA summary saved to: {summary_path.relative_to(project_root)}")


if __name__ == "__main__":
    main()

