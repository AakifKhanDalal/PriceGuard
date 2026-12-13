from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Text, Numeric, Boolean,
    DateTime, ForeignKey, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, nullable=False)
    email = Column(String(150), unique=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    role = Column(String(40), nullable=False, default="analyst")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False, index=True)
    brand = Column(String(120), nullable=False, index=True)
    category = Column(String(120), nullable=False, index=True)
    map_price = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), nullable=False, default="INR")
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    retailer_links = relationship("RetailerProduct", back_populates="product", cascade="all, delete-orphan")
    violations = relationship("Violation", back_populates="product", cascade="all, delete-orphan")
    map_rules = relationship("MapRule", back_populates="product", cascade="all, delete-orphan")


class Retailer(Base):
    __tablename__ = "retailers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), unique=True, nullable=False, index=True)
    base_url = Column(String(500), nullable=False)
    monitoring_status = Column(String(30), nullable=False, default="active")
    rate_limit_seconds = Column(Numeric(5, 2), nullable=False, default=1.0)
    price_selector = Column(String(255), default=".product-price")
    availability_selector = Column(String(255), default=".stock-status")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    product_links = relationship("RetailerProduct", back_populates="retailer", cascade="all, delete-orphan")
    violations = relationship("Violation", back_populates="retailer", cascade="all, delete-orphan")


class RetailerProduct(Base):
    __tablename__ = "retailer_products"
    __table_args__ = (
        UniqueConstraint("product_id", "retailer_id", name="uq_retailer_product"),
        Index("idx_rp_prod_ret", "product_id", "retailer_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    retailer_id = Column(Integer, ForeignKey("retailers.id", ondelete="CASCADE"), nullable=False)
    retailer_sku = Column(String(100), nullable=False)
    product_url = Column(String(1000), nullable=False)
    fixture_file = Column(String(255), nullable=True)
    is_monitored = Column(Boolean, nullable=False, default=True)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    product = relationship("Product", back_populates="retailer_links")
    retailer = relationship("Retailer", back_populates="product_links")
    price_records = relationship("PriceRecord", back_populates="retailer_product", cascade="all, delete-orphan")
    violations = relationship("Violation", back_populates="retailer_product", cascade="all, delete-orphan")


class MapRule(Base):
    __tablename__ = "map_rules"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=True)
    brand = Column(String(120), nullable=True)
    category = Column(String(120), nullable=True)
    grace_percentage = Column(Numeric(5, 2), nullable=False, default=0.00)
    minor_threshold_pct = Column(Numeric(5, 2), nullable=False, default=3.00)
    major_threshold_pct = Column(Numeric(5, 2), nullable=False, default=10.00)
    stale_after_hours = Column(Integer, nullable=False, default=48)
    alert_on_violation = Column(Boolean, nullable=False, default=True)
    is_active = Column(Boolean, nullable=False, default=True)
    effective_from = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    product = relationship("Product", back_populates="map_rules")


class ScrapingJob(Base):
    __tablename__ = "scraping_jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_type = Column(String(50), nullable=False, default="manual")
    status = Column(String(30), nullable=False, default="running")
    total_targets = Column(Integer, nullable=False, default=0)
    succeeded_count = Column(Integer, nullable=False, default=0)
    failed_count = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    logs = relationship("ScrapingLog", back_populates="job", cascade="all, delete-orphan")


class PriceRecord(Base):
    __tablename__ = "price_records"
    __table_args__ = (
        Index("idx_pr_rp_extracted", "retailer_product_id", "extracted_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    retailer_product_id = Column(Integer, ForeignKey("retailer_products.id", ondelete="CASCADE"), nullable=False)
    scraping_job_id = Column(Integer, ForeignKey("scraping_jobs.id", ondelete="SET NULL"), nullable=True)
    extracted_title = Column(String(255), nullable=True)
    advertised_price = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), nullable=False, default="INR")
    availability = Column(String(60), nullable=False, default="In Stock")
    source_url = Column(String(1000), nullable=False)
    data_origin = Column(String(30), nullable=False, default="fixture")
    is_valid = Column(Boolean, nullable=False, default=True)
    extracted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    retailer_product = relationship("RetailerProduct", back_populates="price_records")


class ScrapingLog(Base):
    __tablename__ = "scraping_logs"

    id = Column(Integer, primary_key=True, index=True)
    scraping_job_id = Column(Integer, ForeignKey("scraping_jobs.id", ondelete="CASCADE"), nullable=True)
    retailer_product_id = Column(Integer, ForeignKey("retailer_products.id", ondelete="SET NULL"), nullable=True)
    source_url = Column(String(1000), nullable=False)
    http_status = Column(Integer, nullable=True)
    status = Column(String(30), nullable=False)
    raw_price_text = Column(String(100), nullable=True)
    error_message = Column(Text, nullable=True)
    duration_ms = Column(Integer, nullable=False, default=0)
    logged_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    job = relationship("ScrapingJob", back_populates="logs")


class Violation(Base):
    __tablename__ = "violations"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    retailer_id = Column(Integer, ForeignKey("retailers.id", ondelete="CASCADE"), nullable=False)
    retailer_product_id = Column(Integer, ForeignKey("retailer_products.id", ondelete="CASCADE"), nullable=False)
    price_record_id = Column(Integer, ForeignKey("price_records.id", ondelete="CASCADE"), nullable=False)
    map_price = Column(Numeric(12, 2), nullable=False)
    advertised_price = Column(Numeric(12, 2), nullable=False)
    price_difference = Column(Numeric(12, 2), nullable=False)
    violation_percentage = Column(Numeric(6, 2), nullable=False)
    severity = Column(String(20), nullable=False, index=True)
    status = Column(String(30), nullable=False, default="open", index=True)
    fingerprint = Column(String(128), unique=True, nullable=False)
    detected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    product = relationship("Product", back_populates="violations")
    retailer = relationship("Retailer", back_populates="violations")
    retailer_product = relationship("RetailerProduct", back_populates="violations")
    price_record = relationship("PriceRecord")
    reviews = relationship("ViolationReview", back_populates="violation", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="violation", cascade="all, delete-orphan")


class ViolationReview(Base):
    __tablename__ = "violation_reviews"

    id = Column(Integer, primary_key=True, index=True)
    violation_id = Column(Integer, ForeignKey("violations.id", ondelete="CASCADE"), nullable=False)
    reviewer_name = Column(String(120), nullable=False, default="Compliance Officer")
    action_taken = Column(String(50), nullable=False)
    notes = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    violation = relationship("Violation", back_populates="reviews")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    violation_id = Column(Integer, ForeignKey("violations.id", ondelete="CASCADE"), nullable=False)
    channel = Column(String(30), nullable=False, default="dashboard")
    severity = Column(String(20), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    dedup_key = Column(String(128), unique=True, nullable=False)
    is_read = Column(Boolean, nullable=False, default=False)
    email_sent = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    violation = relationship("Violation", back_populates="alerts")