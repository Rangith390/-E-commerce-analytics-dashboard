-- ============================================================================
-- Phase 5: SQL Business Analysis - PostgreSQL Database & Schema Setup
-- Project: E-Commerce Delivery & Customer Experience Analytics
-- Target Database: ecommerce_analytics
--
-- Usage with psql:
--   1. Create the database (run connected to 'postgres'):
--        CREATE DATABASE ecommerce_analytics;
--   2. Connect to ecommerce_analytics:
--        \c ecommerce_analytics
--   3. Execute this script:
--        \i sql/01_database_setup.sql
--
-- Note: sql/02_data_import.py also creates the database if missing and
-- executes this schema script automatically before loading data/processed/.
-- ============================================================================

-- 1. Customers
CREATE TABLE IF NOT EXISTS customers (
    customer_id               VARCHAR(50) PRIMARY KEY,
    customer_unique_id        VARCHAR(50) NOT NULL,
    customer_zip_code_prefix  VARCHAR(10) NOT NULL,
    customer_city             VARCHAR(100) NOT NULL,
    customer_state            VARCHAR(10) NOT NULL
);

-- 2. Sellers
CREATE TABLE IF NOT EXISTS sellers (
    seller_id               VARCHAR(50) PRIMARY KEY,
    seller_zip_code_prefix  VARCHAR(10) NOT NULL,
    seller_city             VARCHAR(100) NOT NULL,
    seller_state            VARCHAR(10) NOT NULL
);

-- 3. Product Category Name Translation
CREATE TABLE IF NOT EXISTS product_category_name_translation (
    product_category_name          VARCHAR(100) PRIMARY KEY,
    product_category_name_english  VARCHAR(100) NOT NULL
);

-- 4. Products
-- Note: product_category_name is intentionally not constrained by a foreign key
-- to product_category_name_translation so untranslated categories ('unknown',
-- 'pc_gamer', 'portateis_cozinha_e_preparadores_de_alimentos') are preserved.
CREATE TABLE IF NOT EXISTS products (
    product_id                  VARCHAR(50) PRIMARY KEY,
    product_category_name       VARCHAR(100),
    product_name_lenght         INTEGER,
    product_description_lenght  INTEGER,
    product_photos_qty          INTEGER,
    product_weight_g            NUMERIC(12, 2),
    product_length_cm           NUMERIC(10, 2),
    product_height_cm           NUMERIC(10, 2),
    product_width_cm            NUMERIC(10, 2)
);

-- 5. Orders
CREATE TABLE IF NOT EXISTS orders (
    order_id                        VARCHAR(50) PRIMARY KEY,
    customer_id                     VARCHAR(50) NOT NULL REFERENCES customers(customer_id),
    order_status                    VARCHAR(30) NOT NULL,
    order_purchase_timestamp        TIMESTAMP NOT NULL,
    order_approved_at               TIMESTAMP,
    order_delivered_carrier_date    TIMESTAMP,
    order_delivered_customer_date   TIMESTAMP,
    order_estimated_delivery_date   TIMESTAMP NOT NULL,
    flag_approved_before_purchase   BOOLEAN NOT NULL,
    flag_carrier_before_purchase    BOOLEAN NOT NULL,
    flag_carrier_before_approved    BOOLEAN NOT NULL,
    flag_customer_before_purchase   BOOLEAN NOT NULL,
    flag_customer_before_approved   BOOLEAN NOT NULL,
    flag_customer_before_carrier    BOOLEAN NOT NULL,
    flag_estimated_before_purchase  BOOLEAN NOT NULL,
    has_invalid_date_sequence       BOOLEAN NOT NULL
);

-- 6. Order Items
CREATE TABLE IF NOT EXISTS order_items (
    order_id             VARCHAR(50) NOT NULL REFERENCES orders(order_id),
    order_item_id        INTEGER NOT NULL,
    product_id           VARCHAR(50) NOT NULL REFERENCES products(product_id),
    seller_id            VARCHAR(50) NOT NULL REFERENCES sellers(seller_id),
    shipping_limit_date  TIMESTAMP NOT NULL,
    price                NUMERIC(12, 2) NOT NULL,
    freight_value        NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);

-- 7. Order Payments (composite PK preserves multiple payment transactions per order)
CREATE TABLE IF NOT EXISTS order_payments (
    order_id              VARCHAR(50) NOT NULL REFERENCES orders(order_id),
    payment_sequential    INTEGER NOT NULL,
    payment_type          VARCHAR(30) NOT NULL,
    payment_installments  INTEGER NOT NULL,
    payment_value         NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

-- 8. Order Reviews (composite PK preserves multi-review orders & duplicate review_ids)
CREATE TABLE IF NOT EXISTS order_reviews (
    review_id                VARCHAR(50) NOT NULL,
    order_id                 VARCHAR(50) NOT NULL REFERENCES orders(order_id),
    review_score             SMALLINT NOT NULL CHECK (review_score BETWEEN 1 AND 5),
    review_comment_title     TEXT,
    review_comment_message   TEXT,
    review_creation_date     TIMESTAMP NOT NULL,
    review_answer_timestamp  TIMESTAMP NOT NULL,
    is_valid_review_score    BOOLEAN NOT NULL,
    PRIMARY KEY (review_id, order_id)
);

-- 9. Geolocation (surrogate PK preserves repeated ZIP prefixes with distinct points)
CREATE TABLE IF NOT EXISTS geolocation (
    geolocation_id               BIGSERIAL PRIMARY KEY,
    geolocation_zip_code_prefix  VARCHAR(10) NOT NULL,
    geolocation_lat              DOUBLE PRECISION NOT NULL,
    geolocation_lng              DOUBLE PRECISION NOT NULL,
    geolocation_city             VARCHAR(100) NOT NULL,
    geolocation_state            VARCHAR(10) NOT NULL,
    is_outside_brazil_bbox       BOOLEAN NOT NULL
);

-- Analytical indexes for join and filter performance
CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(order_status);
CREATE INDEX IF NOT EXISTS idx_orders_purchase_ts ON orders(order_purchase_timestamp);
CREATE INDEX IF NOT EXISTS idx_order_items_product_id ON order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_order_items_seller_id ON order_items(seller_id);
CREATE INDEX IF NOT EXISTS idx_order_payments_order_id ON order_payments(order_id);
CREATE INDEX IF NOT EXISTS idx_order_reviews_order_id ON order_reviews(order_id);
CREATE INDEX IF NOT EXISTS idx_geolocation_zip_prefix ON geolocation(geolocation_zip_code_prefix);
