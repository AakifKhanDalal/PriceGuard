-- PostgreSQL 15+ Schema for PriceGuard
BEGIN;

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(80) UNIQUE NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    role VARCHAR(40) NOT NULL DEFAULT 'analyst',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    sku VARCHAR(64) UNIQUE NOT NULL,
    name VARCHAR(200) NOT NULL,
    brand VARCHAR(120) NOT NULL,
    category VARCHAR(120) NOT NULL,
    map_price NUMERIC(12, 2) NOT NULL CHECK (map_price > 0),
    currency VARCHAR(10) NOT NULL DEFAULT 'INR',
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_products_sku ON products(sku);
CREATE INDEX idx_products_brand_cat ON products(brand, category);

CREATE TABLE IF NOT EXISTS retailers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) UNIQUE NOT NULL,
    base_url VARCHAR(500) NOT NULL,
    monitoring_status VARCHAR(30) NOT NULL DEFAULT 'active', -- active, paused, error
    rate_limit_seconds NUMERIC(5, 2) NOT NULL DEFAULT 1.0,
    price_selector VARCHAR(255) DEFAULT '.product-price',
    availability_selector VARCHAR(255) DEFAULT '.stock-status',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS retailer_products (
    id SERIAL PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    retailer_id INTEGER NOT NULL REFERENCES retailers(id) ON DELETE CASCADE,
    retailer_sku VARCHAR(100) NOT NULL,
    product_url VARCHAR(1000) NOT NULL,
    fixture_file VARCHAR(255), -- Points to local HTML fixture for deterministic demos
    is_monitored BOOLEAN NOT NULL DEFAULT TRUE,
    last_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_retailer_product UNIQUE (product_id, retailer_id)
);
CREATE INDEX idx_rp_product ON retailer_products(product_id);
CREATE INDEX idx_rp_retailer ON retailer_products(retailer_id);

CREATE TABLE IF NOT EXISTS map_rules (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    product_id INTEGER REFERENCES products(id) ON DELETE CASCADE,
    brand VARCHAR(120),
    category VARCHAR(120),
    grace_percentage NUMERIC(5, 2) NOT NULL DEFAULT 0.00,
    minor_threshold_pct NUMERIC(5, 2) NOT NULL DEFAULT 3.00,
    major_threshold_pct NUMERIC(5, 2) NOT NULL DEFAULT 10.00,
    stale_after_hours INTEGER NOT NULL DEFAULT 48,
    alert_on_violation BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    effective_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS scraping_jobs (
    id SERIAL PRIMARY KEY,
    job_type VARCHAR(50) NOT NULL DEFAULT 'manual', -- manual, scheduled, single
    status VARCHAR(30) NOT NULL DEFAULT 'running', -- running, completed, failed
    total_targets INTEGER NOT NULL DEFAULT 0,
    succeeded_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS price_records (
    id SERIAL PRIMARY KEY,
    retailer_product_id INTEGER NOT NULL REFERENCES retailer_products(id) ON DELETE CASCADE,
    scraping_job_id INTEGER REFERENCES scraping_jobs(id) ON DELETE SET NULL,
    extracted_title VARCHAR(255),
    advertised_price NUMERIC(12, 2) NOT NULL,
    currency VARCHAR(10) NOT NULL DEFAULT 'INR',
    availability VARCHAR(60) NOT NULL DEFAULT 'In Stock',
    source_url VARCHAR(1000) NOT NULL,
    data_origin VARCHAR(30) NOT NULL DEFAULT 'fixture', -- fixture, live_http, sample_seed
    is_valid BOOLEAN NOT NULL DEFAULT TRUE,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_price_records_rp_time ON price_records(retailer_product_id, extracted_at DESC);

CREATE TABLE IF NOT EXISTS scraping_logs (
    id SERIAL PRIMARY KEY,
    scraping_job_id INTEGER REFERENCES scraping_jobs(id) ON DELETE CASCADE,
    retailer_product_id INTEGER REFERENCES retailer_products(id) ON DELETE SET NULL,
    source_url VARCHAR(1000) NOT NULL,
    http_status INTEGER,
    status VARCHAR(30) NOT NULL, -- success, parse_error, http_error, timeout, invalid_price
    raw_price_text VARCHAR(100),
    error_message TEXT,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    logged_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS violations (
    id SERIAL PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    retailer_id INTEGER NOT NULL REFERENCES retailers(id) ON DELETE CASCADE,
    retailer_product_id INTEGER NOT NULL REFERENCES retailer_products(id) ON DELETE CASCADE,
    price_record_id INTEGER NOT NULL REFERENCES price_records(id) ON DELETE CASCADE,
    map_price NUMERIC(12, 2) NOT NULL,
    advertised_price NUMERIC(12, 2) NOT NULL,
    price_difference NUMERIC(12, 2) NOT NULL,
    violation_percentage NUMERIC(6, 2) NOT NULL,
    severity VARCHAR(20) NOT NULL, -- minor, moderate, critical
    status VARCHAR(30) NOT NULL DEFAULT 'open', -- open, under_review, resolved, dismissed
    fingerprint VARCHAR(128) UNIQUE NOT NULL,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_violations_status ON violations(status);
CREATE INDEX idx_violations_severity ON violations(severity);
CREATE INDEX idx_violations_detected ON violations(detected_at DESC);

CREATE TABLE IF NOT EXISTS violation_reviews (
    id SERIAL PRIMARY KEY,
    violation_id INTEGER NOT NULL REFERENCES violations(id) ON DELETE CASCADE,
    reviewer_name VARCHAR(120) NOT NULL DEFAULT 'Compliance Officer',
    action_taken VARCHAR(50) NOT NULL,
    notes TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS alerts (
    id SERIAL PRIMARY KEY,
    violation_id INTEGER NOT NULL REFERENCES violations(id) ON DELETE CASCADE,
    channel VARCHAR(30) NOT NULL DEFAULT 'dashboard', -- dashboard, email
    severity VARCHAR(20) NOT NULL,
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    dedup_key VARCHAR(128) UNIQUE NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    email_sent BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;