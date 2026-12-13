from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator
import re


SKU_PATTERN = re.compile(r"^[A-Za-z0-9\-_]{3,64}$")


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=2, max_length=200)
    brand: str = Field(..., min_length=1, max_length=120)
    category: str = Field(..., min_length=1, max_length=120)
    map_price: float = Field(..., gt=0)
    currency: str = Field(default="INR", max_length=10)
    description: Optional[str] = None
    is_active: bool = True

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, v: str) -> str:
        v = v.strip().upper()
        if not SKU_PATTERN.match(v):
            raise ValueError("SKU must be 3-64 alphanumeric characters, hyphens, or underscores.")
        return v


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    brand: Optional[str] = Field(None, min_length=1, max_length=120)
    category: Optional[str] = Field(None, min_length=1, max_length=120)
    map_price: Optional[float] = Field(None, gt=0)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class ProductOut(BaseModel):
    id: int
    sku: str
    name: str
    brand: str
    category: str
    map_price: float
    currency: str
    description: Optional[str]
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class RetailerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    base_url: str = Field(..., min_length=5, max_length=500)
    monitoring_status: str = Field(default="active")
    rate_limit_seconds: float = Field(default=1.0, ge=0)
    price_selector: str = Field(default=".product-price")
    availability_selector: str = Field(default=".stock-status")


class RetailerUpdate(BaseModel):
    name: Optional[str] = None
    base_url: Optional[str] = None
    monitoring_status: Optional[str] = None
    price_selector: Optional[str] = None
    availability_selector: Optional[str] = None


class RetailerOut(BaseModel):
    id: int
    name: str
    base_url: str
    monitoring_status: str
    rate_limit_seconds: float
    price_selector: Optional[str]
    availability_selector: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class RetailerProductCreate(BaseModel):
    product_id: int
    retailer_id: int
    retailer_sku: str = Field(..., min_length=1, max_length=100)
    product_url: str = Field(..., min_length=5, max_length=1000)
    fixture_file: Optional[str] = None
    is_monitored: bool = True


class RetailerProductOut(BaseModel):
    id: int
    product_id: int
    retailer_id: int
    retailer_sku: str
    product_url: str
    fixture_file: Optional[str]
    is_monitored: bool
    last_checked_at: Optional[datetime]
    product_name: Optional[str] = None
    product_sku: Optional[str] = None
    map_price: Optional[float] = None
    retailer_name: Optional[str] = None
    latest_price: Optional[float] = None
    latest_origin: Optional[str] = None
    compliance_status: Optional[str] = None

    model_config = {"from_attributes": True}


class MapRuleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    product_id: Optional[int] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    grace_percentage: float = Field(default=0.0, ge=0.0, le=50.0)
    minor_threshold_pct: float = Field(default=3.0, gt=0.0, le=50.0)
    major_threshold_pct: float = Field(default=10.0, gt=0.0, le=90.0)
    stale_after_hours: int = Field(default=48, ge=1, le=720)
    alert_on_violation: bool = True
    is_active: bool = True


class MapRuleOut(BaseModel):
    id: int
    name: str
    product_id: Optional[int]
    brand: Optional[str]
    category: Optional[str]
    grace_percentage: float
    minor_threshold_pct: float
    major_threshold_pct: float
    stale_after_hours: int
    alert_on_violation: bool
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ViolationReviewCreate(BaseModel):
    reviewer_name: str = Field(default="Compliance Officer", min_length=2, max_length=120)
    status: str = Field(..., pattern="^(open|under_review|resolved|dismissed)$")
    action_taken: str = Field(..., min_length=2, max_length=50)
    notes: str = Field(..., min_length=2)


class ViolationReviewOut(BaseModel):
    id: int
    violation_id: int
    reviewer_name: str
    action_taken: str
    notes: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ViolationOut(BaseModel):
    id: int
    product_id: int
    retailer_id: int
    retailer_product_id: int
    price_record_id: int
    product_sku: str
    product_name: str
    retailer_name: str
    source_url: str
    map_price: float
    advertised_price: float
    price_difference: float
    violation_percentage: float
    severity: str
    status: str
    detected_at: datetime
    reviews: List[ViolationReviewOut] = []


class AlertOut(BaseModel):
    id: int
    violation_id: int
    channel: str
    severity: str
    title: str
    message: str
    is_read: bool
    email_sent: bool
    created_at: datetime

    model_config = {"from_attributes": True}