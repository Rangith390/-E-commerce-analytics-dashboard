"""Phase 5: PostgreSQL Data Import Script.

Creates the `ecommerce_analytics` database (if missing), applies the schema
defined in `sql/01_database_setup.sql`, imports all 9 processed CSV files from
`data/processed/` using PostgreSQL `COPY` (preserving NULLs, multiple payments,
and multiple reviews), and validates imported row counts against source CSVs.

Credentials are read exclusively from environment variables:
  - PGHOST / POSTGRES_HOST (default: localhost)
  - PGPORT / POSTGRES_PORT (default: 5432)
  - PGDATABASE / POSTGRES_DB (default: ecommerce_analytics)
  - PGUSER / POSTGRES_USER (default: postgres)
  - PGPASSWORD / POSTGRES_PASSWORD (no default; never hardcoded or logged)
"""

import csv
import os
from pathlib import Path
import sys
import psycopg2
from psycopg2 import sql


# Ordered parent -> child load sequence to satisfy foreign key constraints
IMPORT_SPECS: list[dict] = [
    {
        "table": "customers",
        "filename": "olist_customers_dataset.csv",
        "columns": [
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ],
    },
    {
        "table": "sellers",
        "filename": "olist_sellers_dataset.csv",
        "columns": [
            "seller_id",
            "seller_zip_code_prefix",
            "seller_city",
            "seller_state",
        ],
    },
    {
        "table": "product_category_name_translation",
        "filename": "product_category_name_translation.csv",
        "columns": [
            "product_category_name",
            "product_category_name_english",
        ],
    },
    {
        "table": "products",
        "filename": "olist_products_dataset.csv",
        "columns": [
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ],
    },
    {
        "table": "orders",
        "filename": "olist_orders_dataset.csv",
        "columns": [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
            "flag_approved_before_purchase",
            "flag_carrier_before_purchase",
            "flag_carrier_before_approved",
            "flag_customer_before_purchase",
            "flag_customer_before_approved",
            "flag_customer_before_carrier",
            "flag_estimated_before_purchase",
            "has_invalid_date_sequence",
        ],
    },
    {
        "table": "order_items",
        "filename": "olist_order_items_dataset.csv",
        "columns": [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
        ],
    },
    {
        "table": "order_payments",
        "filename": "olist_order_payments_dataset.csv",
        "columns": [
            "order_id",
            "payment_sequential",
            "payment_type",
            "payment_installments",
            "payment_value",
        ],
    },
    {
        "table": "order_reviews",
        "filename": "olist_order_reviews_dataset.csv",
        "columns": [
            "review_id",
            "order_id",
            "review_score",
            "review_comment_title",
            "review_comment_message",
            "review_creation_date",
            "review_answer_timestamp",
            "is_valid_review_score",
        ],
    },
    {
        "table": "geolocation",
        "filename": "olist_geolocation_dataset.csv",
        "columns": [
            "geolocation_zip_code_prefix",
            "geolocation_lat",
            "geolocation_lng",
            "geolocation_city",
            "geolocation_state",
            "is_outside_brazil_bbox",
        ],
    },
]


def get_project_root() -> Path:
    """Resolve the project root directory relative to this script."""
    if "__file__" in globals():
        return Path(__file__).resolve().parent.parent

    cwd = Path(".")
    return cwd if (cwd / "data" / "processed").exists() else cwd.parent


def get_db_config() -> dict[str, str | int | None]:
    """Read PostgreSQL connection parameters strictly from environment variables."""
    host = os.getenv("PGHOST") or os.getenv("POSTGRES_HOST") or "localhost"
    port_raw = os.getenv("PGPORT") or os.getenv("POSTGRES_PORT") or "5432"
    dbname = os.getenv("PGDATABASE") or os.getenv("POSTGRES_DB") or "ecommerce_analytics"
    user = os.getenv("PGUSER") or os.getenv("POSTGRES_USER") or "postgres"
    password = os.getenv("PGPASSWORD") or os.getenv("POSTGRES_PASSWORD")

    try:
        port = int(port_raw)
    except ValueError as exc:
        raise ValueError(f"Invalid PGPORT/POSTGRES_PORT value: {port_raw}") from exc

    return {
        "host": host,
        "port": port,
        "dbname": dbname,
        "user": user,
        "password": password,
    }


def ensure_database_exists(config: dict[str, str | int | None]) -> None:
    """Create the target database if it does not already exist."""
    target_db = str(config["dbname"])
    conn = psycopg2.connect(
        host=config["host"],
        port=config["port"],
        dbname="postgres",
        user=config["user"],
        password=config["password"],
    )
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
            exists = cur.fetchone() is not None
            if not exists:
                cur.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target_db))
                )
                print(f"Created database '{target_db}'.")
            else:
                print(f"Database '{target_db}' already exists.")
    finally:
        conn.close()


def apply_schema(conn, schema_path: Path) -> None:
    """Execute the DDL statements in `sql/01_database_setup.sql`."""
    if not schema_path.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_path}")

    ddl_sql = schema_path.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(ddl_sql)
    conn.commit()
    print(f"Applied schema from {schema_path.name}.")


def count_csv_logical_rows(csv_path: Path) -> int:
    """Count logical data rows in a CSV (handles quoted multi-line fields accurately)."""
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # Skip header row
        return sum(1 for _ in reader)


def truncate_all_tables(conn) -> None:
    """Clear existing rows across all 9 tables in reverse dependency order."""
    tables_reverse = [spec["table"] for spec in reversed(IMPORT_SPECS)]
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("TRUNCATE TABLE {} RESTART IDENTITY CASCADE").format(
                sql.SQL(", ").join(sql.Identifier(tbl) for tbl in tables_reverse)
            )
        )
    conn.commit()


def import_csv_to_table(conn, csv_path: Path, table: str, columns: list[str]) -> None:
    """Stream a processed CSV into PostgreSQL using COPY with NULL '' preservation."""
    copy_stmt = sql.SQL(
        "COPY {} ({}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE, NULL '', ENCODING 'UTF8')"
    ).format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(col) for col in columns),
    )

    with conn.cursor() as cur:
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            cur.copy_expert(copy_stmt.as_string(conn), handle)
    conn.commit()


def validate_null_preservation(conn) -> None:
    """Verify NULL values were preserved (not converted to empty strings) on key columns."""
    checks = [
        ("orders", "order_delivered_customer_date"),
        ("order_reviews", "review_comment_title"),
        ("order_reviews", "review_comment_message"),
        ("products", "product_weight_g"),
    ]
    print("\nNULL Preservation Checks:")
    with conn.cursor() as cur:
        for table, column in checks:
            cur.execute(
                sql.SQL("SELECT COUNT(*) FROM {} WHERE {} IS NULL").format(
                    sql.Identifier(table), sql.Identifier(column)
                )
            )
            null_count = cur.fetchone()[0]
            print(f"  - {table}.{column}: {null_count:,} NULLs preserved")


def main() -> int:
    """Create database/schema, import all 9 processed CSVs, and validate counts."""
    project_root = get_project_root()
    processed_dir = project_root / "data" / "processed"
    schema_path = project_root / "sql" / "01_database_setup.sql"

    try:
        config = get_db_config()
    except ValueError as exc:
        print(f"[ERROR] Database configuration error: {exc}")
        return 1

    if not config["password"]:
        print(
            "[WARNING] PGPASSWORD / POSTGRES_PASSWORD is not set in the environment. "
            "Attempting connection using local PostgreSQL authentication."
        )

    # Log connection target without ever printing password
    print(
        f"Connecting to PostgreSQL at {config['host']}:{config['port']} "
        f"as user '{config['user']}' (target db: '{config['dbname']}')..."
    )

    try:
        ensure_database_exists(config)
        conn = psycopg2.connect(
            host=config["host"],
            port=config["port"],
            dbname=config["dbname"],
            user=config["user"],
            password=config["password"],
        )
    except psycopg2.OperationalError as exc:
        print(f"[ERROR] Unable to connect to PostgreSQL: {exc}")
        return 1

    results: list[dict] = []
    failed_imports: list[tuple[str, str]] = []

    try:
        apply_schema(conn, schema_path)
        truncate_all_tables(conn)

        for spec in IMPORT_SPECS:
            table = spec["table"]
            filename = spec["filename"]
            csv_path = processed_dir / filename

            if not csv_path.exists():
                msg = f"Processed CSV not found: {csv_path}"
                print(f"[FAIL] {table}: {msg}")
                failed_imports.append((table, msg))
                results.append(
                    {
                        "table": table,
                        "csv_rows": None,
                        "db_rows": 0,
                        "missing_records": None,
                        "status": "FAILED (Missing CSV)",
                    }
                )
                continue

            csv_rows = count_csv_logical_rows(csv_path)
            try:
                import_csv_to_table(conn, csv_path, table, spec["columns"])
                with conn.cursor() as cur:
                    cur.execute(
                        sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table))
                    )
                    db_rows = int(cur.fetchone()[0])

                missing_records = csv_rows - db_rows
                status = "PASS" if missing_records == 0 else "MISMATCH"
                if missing_records != 0:
                    failed_imports.append(
                        (table, f"Row count mismatch (CSV={csv_rows:,}, DB={db_rows:,})")
                    )

                print(
                    f"[{status}] {table:<34} CSV={csv_rows:>9,} | DB={db_rows:>9,} | "
                    f"Missing={missing_records:>6,}"
                )
                results.append(
                    {
                        "table": table,
                        "csv_rows": csv_rows,
                        "db_rows": db_rows,
                        "missing_records": missing_records,
                        "status": status,
                    }
                )
            except Exception as exc:
                conn.rollback()
                msg = f"{type(exc).__name__}: {exc}".strip()
                print(f"[FAIL] {table}: {msg}")
                failed_imports.append((table, msg))
                results.append(
                    {
                        "table": table,
                        "csv_rows": csv_rows,
                        "db_rows": 0,
                        "missing_records": csv_rows,
                        "status": "FAILED",
                    }
                )

        print("\n" + "=" * 78)
        print("IMPORT VALIDATION SUMMARY")
        print("=" * 78)
        passed_count = sum(1 for r in results if r["status"] == "PASS")
        print(f"Tables validated successfully: {passed_count} / {len(IMPORT_SPECS)}")

        if failed_imports:
            print("\nFailed Imports / Missing Records Report:")
            for tbl, reason in failed_imports:
                print(f"  - {tbl}: {reason}")
            return 1

        validate_null_preservation(conn)
        print("\nAll 9 processed datasets imported and validated with 0 missing records.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
