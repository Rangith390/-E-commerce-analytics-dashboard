-- ============================================================================
-- Phase 6: SQL Business Analysis
-- Project: E-Commerce Delivery & Customer Experience Analytics
-- Database: ecommerce_analytics (PostgreSQL)
--
-- Notes & Methodology:
--   1. Read-only analytical queries; no database tables or CSVs are modified.
--   2. Revenue definitions are explicitly documented per query:
--        - Platform / Order-Level Revenue: SUM(order_payments.payment_value)
--          aggregated to order_id BEFORE joining to orders or customers.
--        - Merchandising / Category / Seller Revenue: SUM(order_items.price)
--          (item sales excluding freight), alongside freight_value & gross.
--   3. Delivery KPIs exclude undelivered orders, rows with NULL actual/estimated
--      delivery dates, and orders flagged with has_invalid_date_sequence = TRUE.
--   4. Multi-review orders and multi-payment transactions are preserved cleanly.
-- ============================================================================


-- ============================================================================
-- SECTION A: OVERALL BUSINESS KPIs
-- ============================================================================

-- A1. Executive KPI Summary
-- Business Question: What is the overall scale of the marketplace across
-- orders, unique customers, platform payment revenue, AOV, products, and sellers?
-- Revenue Definition: Order-level aggregated payment_value across all paid orders
-- (plus delivered-only payment revenue and order-item merchandise sales GMV).
WITH order_payments_agg AS (
    SELECT
        order_id,
        SUM(payment_value) AS order_payment_total
    FROM order_payments
    GROUP BY order_id
),
order_items_agg AS (
    SELECT
        order_id,
        SUM(price) AS order_item_sales,
        SUM(freight_value) AS order_freight_total
    FROM order_items
    GROUP BY order_id
),
order_level_facts AS (
    SELECT
        o.order_id,
        o.order_status,
        opa.order_payment_total,
        oia.order_item_sales,
        oia.order_freight_total
    FROM orders o
    LEFT JOIN order_payments_agg opa ON o.order_id = opa.order_id
    LEFT JOIN order_items_agg oia ON o.order_id = oia.order_id
)
SELECT
    COUNT(*) AS total_orders,
    COUNT(*) FILTER (WHERE order_status = 'delivered') AS delivered_orders,
    (SELECT COUNT(DISTINCT customer_unique_id) FROM customers) AS total_unique_customers,
    (SELECT COUNT(*) FROM customers) AS total_customer_order_records,
    ROUND(SUM(order_payment_total), 2) AS total_payment_revenue,
    ROUND(SUM(order_payment_total) FILTER (WHERE order_status = 'delivered'), 2) AS delivered_payment_revenue,
    ROUND(AVG(order_payment_total), 2) AS average_order_value_payment,
    ROUND(SUM(order_item_sales), 2) AS total_item_sales_revenue,
    ROUND(SUM(order_freight_total), 2) AS total_freight_revenue,
    (SELECT COUNT(*) FROM products) AS total_products,
    (SELECT COUNT(*) FROM sellers) AS total_sellers
FROM order_level_facts;


-- ============================================================================
-- SECTION B: MONTHLY REVENUE ANALYSIS
-- ============================================================================

-- B1. Monthly Revenue, Order Volume, and Month-over-Month (MoM) Revenue Growth
-- Business Question: How do order volume and total payment revenue evolve
-- month by month, including MoM percentage growth and cumulative revenue?
-- Revenue Definition: Order-level SUM(order_payments.payment_value) grouped by
-- purchase month (DATE_TRUNC('month', order_purchase_timestamp)).
WITH order_payments_agg AS (
    SELECT
        order_id,
        SUM(payment_value) AS order_payment_total
    FROM order_payments
    GROUP BY order_id
),
monthly_metrics AS (
    SELECT
        TO_CHAR(DATE_TRUNC('month', o.order_purchase_timestamp), 'YYYY-MM') AS purchase_month,
        COUNT(o.order_id) AS total_orders,
        COUNT(o.order_id) FILTER (WHERE o.order_status = 'delivered') AS delivered_orders,
        COUNT(opa.order_payment_total) AS paid_orders,
        ROUND(COALESCE(SUM(opa.order_payment_total), 0), 2) AS monthly_revenue,
        ROUND(AVG(opa.order_payment_total), 2) AS avg_order_value
    FROM orders o
    LEFT JOIN order_payments_agg opa ON o.order_id = opa.order_id
    GROUP BY DATE_TRUNC('month', o.order_purchase_timestamp)
)
SELECT
    purchase_month,
    total_orders,
    delivered_orders,
    paid_orders,
    monthly_revenue,
    avg_order_value,
    LAG(monthly_revenue) OVER (ORDER BY purchase_month) AS prev_month_revenue,
    ROUND(
        monthly_revenue - LAG(monthly_revenue) OVER (ORDER BY purchase_month),
        2
    ) AS mom_revenue_diff,
    ROUND(
        (
            (monthly_revenue - LAG(monthly_revenue) OVER (ORDER BY purchase_month))
            / NULLIF(LAG(monthly_revenue) OVER (ORDER BY purchase_month), 0)
        ) * 100.0,
        2
    ) AS mom_revenue_growth_pct,
    ROUND(SUM(monthly_revenue) OVER (ORDER BY purchase_month), 2) AS cumulative_revenue
FROM monthly_metrics
ORDER BY purchase_month;


-- ============================================================================
-- SECTION C: CUSTOMER ANALYSIS
-- ============================================================================

-- C1. Repeat vs One-Time Customers & Average Orders per Customer
-- Business Question: How many unique customers are repeat buyers vs one-time
-- buyers, and what share of orders and payment revenue does each group drive?
-- Note: Olist assigns a new customer_id per order; customer_unique_id identifies
-- the distinct individual customer.
-- Revenue Definition: Order-level SUM(order_payments.payment_value) per customer_unique_id.
WITH order_payments_agg AS (
    SELECT
        order_id,
        SUM(payment_value) AS order_payment_total
    FROM order_payments
    GROUP BY order_id
),
customer_summary AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS order_count,
        COALESCE(SUM(opa.order_payment_total), 0) AS total_spent
    FROM customers c
    INNER JOIN orders o ON c.customer_id = o.customer_id
    LEFT JOIN order_payments_agg opa ON o.order_id = opa.order_id
    GROUP BY c.customer_unique_id
),
segmented AS (
    SELECT
        CASE
            WHEN order_count > 1 THEN 'Repeat Customer'
            ELSE 'One-Time Customer'
        END AS customer_segment,
        order_count,
        total_spent
    FROM customer_summary
)
SELECT
    customer_segment,
    COUNT(*) AS customer_count,
    ROUND((COUNT(*) * 100.0) / SUM(COUNT(*)) OVER (), 2) AS customer_share_pct,
    SUM(order_count) AS total_orders,
    ROUND(AVG(order_count), 4) AS avg_orders_per_customer,
    ROUND(SUM(total_spent), 2) AS total_payment_revenue,
    ROUND((SUM(total_spent) * 100.0) / SUM(SUM(total_spent)) OVER (), 2) AS revenue_share_pct,
    ROUND(AVG(total_spent), 2) AS avg_spend_per_customer
FROM segmented
GROUP BY customer_segment
ORDER BY customer_count DESC;

-- C2. Orders-per-Customer Frequency Distribution
-- Business Question: What is the exact distribution of order counts per unique customer?
WITH customer_order_counts AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS orders_placed
    FROM customers c
    INNER JOIN orders o ON c.customer_id = o.customer_id
    GROUP BY c.customer_unique_id
)
SELECT
    orders_placed,
    COUNT(*) AS customer_count,
    ROUND((COUNT(*) * 100.0) / SUM(COUNT(*)) OVER (), 3) AS customer_pct
FROM customer_order_counts
GROUP BY orders_placed
ORDER BY orders_placed;

-- C3. Top 10 Customers by Total Spending
-- Business Question: Who are the top 10 highest-spending unique customers?
-- Revenue Definition: Order-level SUM(order_payments.payment_value) per customer_unique_id.
WITH order_payments_agg AS (
    SELECT
        order_id,
        SUM(payment_value) AS order_payment_total
    FROM order_payments
    GROUP BY order_id
),
customer_spend AS (
    SELECT
        c.customer_unique_id,
        MAX(c.customer_state) AS customer_state,
        COUNT(DISTINCT o.order_id) AS total_orders,
        ROUND(SUM(opa.order_payment_total), 2) AS total_spent,
        ROUND(AVG(opa.order_payment_total), 2) AS avg_order_value
    FROM customers c
    INNER JOIN orders o ON c.customer_id = o.customer_id
    INNER JOIN order_payments_agg opa ON o.order_id = opa.order_id
    GROUP BY c.customer_unique_id
)
SELECT
    DENSE_RANK() OVER (ORDER BY total_spent DESC) AS spend_rank,
    customer_unique_id,
    customer_state,
    total_orders,
    total_spent,
    avg_order_value
FROM customer_spend
ORDER BY total_spent DESC
LIMIT 10;


-- ============================================================================
-- SECTION D: PRODUCT ANALYSIS
-- ============================================================================

-- D1. Top 10 Product Categories by Revenue
-- Business Question: Which product categories generate the highest item sales revenue?
-- Revenue Definition: Order-item merchandise sales SUM(order_items.price),
-- also reporting freight_value and gross_item_revenue (price + freight_value).
-- Category names are translated via LEFT JOIN so untranslated categories remain visible.
WITH category_sales AS (
    SELECT
        COALESCE(pct.product_category_name_english, p.product_category_name, 'unknown') AS category_name,
        COUNT(*) AS units_sold,
        COUNT(DISTINCT oi.order_id) AS distinct_orders,
        ROUND(SUM(oi.price), 2) AS item_sales_revenue,
        ROUND(SUM(oi.freight_value), 2) AS freight_revenue,
        ROUND(SUM(oi.price + oi.freight_value), 2) AS gross_item_revenue,
        ROUND(AVG(oi.price), 2) AS avg_product_price
    FROM order_items oi
    INNER JOIN products p ON oi.product_id = p.product_id
    LEFT JOIN product_category_name_translation pct
        ON p.product_category_name = pct.product_category_name
    GROUP BY COALESCE(pct.product_category_name_english, p.product_category_name, 'unknown')
)
SELECT
    RANK() OVER (ORDER BY item_sales_revenue DESC) AS revenue_rank,
    category_name,
    units_sold,
    distinct_orders,
    item_sales_revenue,
    ROUND((item_sales_revenue * 100.0) / SUM(item_sales_revenue) OVER (), 2) AS revenue_share_pct,
    freight_revenue,
    gross_item_revenue,
    avg_product_price
FROM category_sales
ORDER BY item_sales_revenue DESC
LIMIT 10;

-- D2. Top 10 Product Categories by Quantity Sold (Order-Item Count)
-- Business Question: Which product categories have the highest unit sales volume?
-- Revenue Definition: Order-item merchandise sales SUM(order_items.price).
WITH category_sales AS (
    SELECT
        COALESCE(pct.product_category_name_english, p.product_category_name, 'unknown') AS category_name,
        COUNT(*) AS quantity_sold,
        COUNT(DISTINCT oi.order_id) AS distinct_orders,
        ROUND(SUM(oi.price), 2) AS item_sales_revenue,
        ROUND(AVG(oi.price), 2) AS avg_product_price
    FROM order_items oi
    INNER JOIN products p ON oi.product_id = p.product_id
    LEFT JOIN product_category_name_translation pct
        ON p.product_category_name = pct.product_category_name
    GROUP BY COALESCE(pct.product_category_name_english, p.product_category_name, 'unknown')
)
SELECT
    RANK() OVER (ORDER BY quantity_sold DESC) AS volume_rank,
    category_name,
    quantity_sold,
    ROUND((quantity_sold * 100.0) / SUM(quantity_sold) OVER (), 2) AS unit_share_pct,
    distinct_orders,
    item_sales_revenue,
    avg_product_price
FROM category_sales
ORDER BY quantity_sold DESC
LIMIT 10;

-- D3. Average Product Price by Category (Top 20 Highest Average Price Categories)
-- Business Question: How does average product price vary across product categories?
-- Revenue Definition: Order-item unit price (order_items.price) averaged per category.
SELECT
    COALESCE(pct.product_category_name_english, p.product_category_name, 'unknown') AS category_name,
    COUNT(*) AS units_sold,
    ROUND(AVG(oi.price), 2) AS avg_product_price,
    ROUND(MIN(oi.price), 2) AS min_product_price,
    ROUND(MAX(oi.price), 2) AS max_product_price,
    ROUND(AVG(oi.freight_value), 2) AS avg_freight_value
FROM order_items oi
INNER JOIN products p ON oi.product_id = p.product_id
LEFT JOIN product_category_name_translation pct
    ON p.product_category_name = pct.product_category_name
GROUP BY COALESCE(pct.product_category_name_english, p.product_category_name, 'unknown')
ORDER BY avg_product_price DESC
LIMIT 20;


-- ============================================================================
-- SECTION E: SELLER ANALYSIS
-- ============================================================================

-- E1. Top 10 Sellers by Revenue (with Order Volume & Delivery Performance)
-- Business Question: Who are the top 10 revenue-generating sellers, and what
-- are their order volumes and on-time/late delivery rates?
-- Revenue Definition: Order-item merchandise sales SUM(order_items.price) per seller.
-- Delivery Performance Grain: Deduplicated (seller_id, order_id) pairs joined
-- to valid delivered orders so multi-item orders are not over-weighted.
WITH seller_sales AS (
    SELECT
        oi.seller_id,
        COUNT(*) AS items_sold,
        COUNT(DISTINCT oi.order_id) AS order_volume,
        ROUND(SUM(oi.price), 2) AS item_sales_revenue,
        ROUND(SUM(oi.freight_value), 2) AS freight_revenue,
        ROUND(SUM(oi.price + oi.freight_value), 2) AS gross_item_revenue
    FROM order_items oi
    GROUP BY oi.seller_id
),
seller_distinct_orders AS (
    SELECT DISTINCT
        seller_id,
        order_id
    FROM order_items
),
valid_delivered_orders AS (
    SELECT
        order_id,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0 AS delivery_days,
        (order_delivered_customer_date > order_estimated_delivery_date) AS is_late
    FROM orders
    WHERE order_status = 'delivered'
      AND order_purchase_timestamp IS NOT NULL
      AND order_delivered_customer_date IS NOT NULL
      AND order_estimated_delivery_date IS NOT NULL
      AND has_invalid_date_sequence = FALSE
),
seller_delivery AS (
    SELECT
        sdo.seller_id,
        COUNT(vdo.order_id) AS valid_delivered_orders,
        ROUND(AVG(vdo.delivery_days)::NUMERIC, 2) AS avg_delivery_days,
        COUNT(*) FILTER (WHERE vdo.is_late) AS late_orders,
        ROUND(
            (COUNT(*) FILTER (WHERE vdo.is_late) * 100.0) / NULLIF(COUNT(vdo.order_id), 0),
            2
        ) AS late_delivery_pct
    FROM seller_distinct_orders sdo
    INNER JOIN valid_delivered_orders vdo ON sdo.order_id = vdo.order_id
    GROUP BY sdo.seller_id
)
SELECT
    RANK() OVER (ORDER BY ss.item_sales_revenue DESC) AS revenue_rank,
    ss.seller_id,
    s.seller_state,
    ss.item_sales_revenue,
    ss.freight_revenue,
    ss.gross_item_revenue,
    ss.items_sold,
    ss.order_volume,
    COALESCE(sd.valid_delivered_orders, 0) AS valid_delivered_orders,
    sd.avg_delivery_days,
    sd.late_delivery_pct
FROM seller_sales ss
INNER JOIN sellers s ON ss.seller_id = s.seller_id
LEFT JOIN seller_delivery sd ON ss.seller_id = sd.seller_id
ORDER BY ss.item_sales_revenue DESC
LIMIT 10;

-- E2. Seller Order Volume & Delivery Performance Distribution (Top 15 by Volume)
-- Business Question: Which sellers handle the highest order volumes, and how
-- reliable is their delivery timeliness?
-- Revenue Definition: Order-item merchandise sales SUM(order_items.price) per seller.
WITH seller_distinct_orders AS (
    SELECT DISTINCT
        seller_id,
        order_id
    FROM order_items
),
seller_sales AS (
    SELECT
        seller_id,
        COUNT(*) AS items_sold,
        COUNT(DISTINCT order_id) AS order_volume,
        ROUND(SUM(price), 2) AS item_sales_revenue
    FROM order_items
    GROUP BY seller_id
),
valid_delivered_orders AS (
    SELECT
        order_id,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0 AS delivery_days,
        (order_delivered_customer_date > order_estimated_delivery_date) AS is_late
    FROM orders
    WHERE order_status = 'delivered'
      AND order_purchase_timestamp IS NOT NULL
      AND order_delivered_customer_date IS NOT NULL
      AND order_estimated_delivery_date IS NOT NULL
      AND has_invalid_date_sequence = FALSE
),
seller_delivery AS (
    SELECT
        sdo.seller_id,
        COUNT(vdo.order_id) AS valid_delivered_orders,
        ROUND(AVG(vdo.delivery_days)::NUMERIC, 2) AS avg_delivery_days,
        ROUND(
            (COUNT(*) FILTER (WHERE NOT vdo.is_late) * 100.0) / NULLIF(COUNT(vdo.order_id), 0),
            2
        ) AS on_time_delivery_pct,
        ROUND(
            (COUNT(*) FILTER (WHERE vdo.is_late) * 100.0) / NULLIF(COUNT(vdo.order_id), 0),
            2
        ) AS late_delivery_pct
    FROM seller_distinct_orders sdo
    INNER JOIN valid_delivered_orders vdo ON sdo.order_id = vdo.order_id
    GROUP BY sdo.seller_id
)
SELECT
    RANK() OVER (ORDER BY ss.order_volume DESC) AS volume_rank,
    ss.seller_id,
    s.seller_state,
    ss.order_volume,
    ss.items_sold,
    ss.item_sales_revenue,
    sd.valid_delivered_orders,
    sd.avg_delivery_days,
    sd.on_time_delivery_pct,
    sd.late_delivery_pct
FROM seller_sales ss
INNER JOIN sellers s ON ss.seller_id = s.seller_id
LEFT JOIN seller_delivery sd ON ss.seller_id = sd.seller_id
ORDER BY ss.order_volume DESC
LIMIT 15;


-- ============================================================================
-- SECTION F: DELIVERY ANALYSIS
-- ============================================================================

-- F1. Delivery Cohort Audit & Overall Delivery Performance KPIs
-- Business Question: What are the average delivery time, on-time percentage,
-- and late percentage, and how many orders are excluded due to status or dates?
-- Methodology: Excludes undelivered orders, missing actual/estimated delivery
-- dates, and orders with has_invalid_date_sequence = TRUE.
WITH order_audit AS (
    SELECT
        COUNT(*) AS total_orders,
        COUNT(*) FILTER (WHERE order_status <> 'delivered') AS excluded_undelivered,
        COUNT(*) FILTER (
            WHERE order_status = 'delivered'
              AND (
                  order_purchase_timestamp IS NULL
                  OR order_delivered_customer_date IS NULL
                  OR order_estimated_delivery_date IS NULL
              )
        ) AS excluded_missing_dates,
        COUNT(*) FILTER (
            WHERE order_status = 'delivered'
              AND order_purchase_timestamp IS NOT NULL
              AND order_delivered_customer_date IS NOT NULL
              AND order_estimated_delivery_date IS NOT NULL
              AND has_invalid_date_sequence = TRUE
        ) AS excluded_invalid_sequence
    FROM orders
),
valid_delivered AS (
    SELECT
        order_id,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0 AS delivery_days,
        EXTRACT(EPOCH FROM (order_estimated_delivery_date - order_purchase_timestamp)) / 86400.0 AS estimated_days,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_estimated_delivery_date)) / 86400.0 AS delay_vs_est_days,
        (order_delivered_customer_date <= order_estimated_delivery_date) AS is_on_time,
        (order_delivered_customer_date > order_estimated_delivery_date) AS is_late
    FROM orders
    WHERE order_status = 'delivered'
      AND order_purchase_timestamp IS NOT NULL
      AND order_delivered_customer_date IS NOT NULL
      AND order_estimated_delivery_date IS NOT NULL
      AND has_invalid_date_sequence = FALSE
)
SELECT
    oa.total_orders,
    oa.excluded_undelivered,
    oa.excluded_missing_dates,
    oa.excluded_invalid_sequence,
    COUNT(vd.order_id) AS valid_delivered_orders,
    ROUND(AVG(vd.delivery_days)::NUMERIC, 2) AS avg_delivery_time_days,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY vd.delivery_days))::NUMERIC, 2) AS median_delivery_time_days,
    ROUND(AVG(vd.estimated_days)::NUMERIC, 2) AS avg_estimated_time_days,
    ROUND(AVG(vd.delay_vs_est_days)::NUMERIC, 2) AS avg_delay_vs_estimated_days,
    COUNT(*) FILTER (WHERE vd.is_on_time) AS on_time_orders,
    ROUND((COUNT(*) FILTER (WHERE vd.is_on_time) * 100.0) / COUNT(vd.order_id), 2) AS on_time_delivery_pct,
    COUNT(*) FILTER (WHERE vd.is_late) AS late_orders,
    ROUND((COUNT(*) FILTER (WHERE vd.is_late) * 100.0) / COUNT(vd.order_id), 2) AS late_delivery_pct
FROM order_audit oa
CROSS JOIN valid_delivered vd
GROUP BY
    oa.total_orders,
    oa.excluded_undelivered,
    oa.excluded_missing_dates,
    oa.excluded_invalid_sequence;

-- F2. State-Wise Delivery Performance
-- Business Question: How do delivery speed and late-delivery rates vary across
-- customer states?
WITH valid_delivered_state AS (
    SELECT
        o.order_id,
        c.customer_state,
        EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_purchase_timestamp)) / 86400.0 AS delivery_days,
        EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_estimated_delivery_date)) / 86400.0 AS delay_vs_est_days,
        (o.order_delivered_customer_date <= o.order_estimated_delivery_date) AS is_on_time,
        (o.order_delivered_customer_date > o.order_estimated_delivery_date) AS is_late
    FROM orders o
    INNER JOIN customers c ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
      AND o.order_purchase_timestamp IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
      AND o.has_invalid_date_sequence = FALSE
)
SELECT
    RANK() OVER (
        ORDER BY (COUNT(*) FILTER (WHERE is_late) * 100.0) / COUNT(*) DESC
    ) AS late_pct_rank,
    customer_state,
    COUNT(*) AS valid_delivered_orders,
    ROUND(AVG(delivery_days)::NUMERIC, 2) AS avg_delivery_days,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY delivery_days))::NUMERIC, 2) AS median_delivery_days,
    ROUND(AVG(delay_vs_est_days)::NUMERIC, 2) AS avg_delay_vs_estimated_days,
    COUNT(*) FILTER (WHERE is_on_time) AS on_time_orders,
    ROUND((COUNT(*) FILTER (WHERE is_on_time) * 100.0) / COUNT(*), 2) AS on_time_delivery_pct,
    COUNT(*) FILTER (WHERE is_late) AS late_orders,
    ROUND((COUNT(*) FILTER (WHERE is_late) * 100.0) / COUNT(*), 2) AS late_delivery_pct
FROM valid_delivered_state
GROUP BY customer_state
ORDER BY late_delivery_pct DESC;


-- ============================================================================
-- SECTION G: CUSTOMER SATISFACTION
-- ============================================================================

-- G1. Overall Customer Satisfaction & Sentiment Breakdown
-- Business Question: What is the overall average review score and the share of
-- positive (4-5), neutral (3), and negative (1-2) reviews?
-- Grain: 1 row per review (review_id, order_id), keeping multi-review orders visible.
SELECT
    COUNT(*) AS total_reviews,
    COUNT(DISTINCT order_id) AS distinct_reviewed_orders,
    ROUND(AVG(review_score)::NUMERIC, 3) AS avg_review_score,
    COUNT(*) FILTER (WHERE review_score IN (4, 5)) AS positive_reviews,
    ROUND((COUNT(*) FILTER (WHERE review_score IN (4, 5)) * 100.0) / COUNT(*), 2) AS positive_review_pct,
    COUNT(*) FILTER (WHERE review_score = 3) AS neutral_reviews,
    ROUND((COUNT(*) FILTER (WHERE review_score = 3) * 100.0) / COUNT(*), 2) AS neutral_review_pct,
    COUNT(*) FILTER (WHERE review_score IN (1, 2)) AS negative_reviews,
    ROUND((COUNT(*) FILTER (WHERE review_score IN (1, 2)) * 100.0) / COUNT(*), 2) AS negative_review_pct
FROM order_reviews
WHERE is_valid_review_score = TRUE;

-- G2. Review Score Distribution (Ratings 1 to 5)
-- Business Question: How many reviews fall into each rating from 1 to 5?
SELECT
    review_score,
    CASE
        WHEN review_score IN (4, 5) THEN 'Positive'
        WHEN review_score = 3 THEN 'Neutral'
        ELSE 'Negative'
    END AS sentiment_category,
    COUNT(*) AS review_count,
    ROUND((COUNT(*) * 100.0) / SUM(COUNT(*)) OVER (), 2) AS review_pct
FROM order_reviews
WHERE is_valid_review_score = TRUE
GROUP BY review_score
ORDER BY review_score;

-- G3. Review Score Comparison Between On-Time and Late Deliveries
-- Business Question: How do customer review scores and sentiment differ between
-- on-time and late deliveries?
-- Grain: 1 row per review joined to valid delivered orders (keeping multiple
-- reviews per order visible; excluding undelivered or invalid-sequence orders).
WITH valid_delivered_orders AS (
    SELECT
        order_id,
        CASE
            WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 'Late'
            ELSE 'On-Time'
        END AS delivery_timeliness,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_estimated_delivery_date)) / 86400.0 AS delay_vs_est_days
    FROM orders
    WHERE order_status = 'delivered'
      AND order_purchase_timestamp IS NOT NULL
      AND order_delivered_customer_date IS NOT NULL
      AND order_estimated_delivery_date IS NOT NULL
      AND has_invalid_date_sequence = FALSE
)
SELECT
    vdo.delivery_timeliness,
    COUNT(r.review_id) AS review_count,
    ROUND(AVG(r.review_score)::NUMERIC, 3) AS avg_review_score,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY r.review_score))::NUMERIC, 1) AS median_review_score,
    ROUND((COUNT(*) FILTER (WHERE r.review_score IN (4, 5)) * 100.0) / COUNT(*), 2) AS positive_pct,
    ROUND((COUNT(*) FILTER (WHERE r.review_score = 3) * 100.0) / COUNT(*), 2) AS neutral_pct,
    ROUND((COUNT(*) FILTER (WHERE r.review_score IN (1, 2)) * 100.0) / COUNT(*), 2) AS negative_pct
FROM order_reviews r
INNER JOIN valid_delivered_orders vdo ON r.order_id = vdo.order_id
WHERE r.is_valid_review_score = TRUE
GROUP BY vdo.delivery_timeliness
ORDER BY avg_review_score DESC;

-- G4. Review Score Breakdown by Delivery Delay Severity Bucket
-- Business Question: How sharply does customer satisfaction drop as delivery
-- delay increases?
WITH valid_delivered_orders AS (
    SELECT
        order_id,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_estimated_delivery_date)) / 86400.0 AS delay_vs_est_days
    FROM orders
    WHERE order_status = 'delivered'
      AND order_purchase_timestamp IS NOT NULL
      AND order_delivered_customer_date IS NOT NULL
      AND order_estimated_delivery_date IS NOT NULL
      AND has_invalid_date_sequence = FALSE
),
bucketed AS (
    SELECT
        r.review_score,
        CASE
            WHEN vdo.delay_vs_est_days <= -7.0 THEN '1. Early (>7d early)'
            WHEN vdo.delay_vs_est_days <= -1.0 THEN '2. Early (1-7d early)'
            WHEN vdo.delay_vs_est_days <= 0.0  THEN '3. On-Time (<=1d early)'
            WHEN vdo.delay_vs_est_days <= 3.0  THEN '4. Late (0-3d)'
            WHEN vdo.delay_vs_est_days <= 7.0  THEN '5. Late (3-7d)'
            WHEN vdo.delay_vs_est_days <= 14.0 THEN '6. Late (7-14d)'
            ELSE '7. Late (>14d)'
        END AS delay_bucket
    FROM order_reviews r
    INNER JOIN valid_delivered_orders vdo ON r.order_id = vdo.order_id
    WHERE r.is_valid_review_score = TRUE
)
SELECT
    delay_bucket,
    COUNT(*) AS review_count,
    ROUND(AVG(review_score)::NUMERIC, 3) AS avg_review_score,
    ROUND((COUNT(*) FILTER (WHERE review_score IN (4, 5)) * 100.0) / COUNT(*), 2) AS positive_pct,
    ROUND((COUNT(*) FILTER (WHERE review_score IN (1, 2)) * 100.0) / COUNT(*), 2) AS negative_pct
FROM bucketed
GROUP BY delay_bucket
ORDER BY delay_bucket;
