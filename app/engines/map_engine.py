from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, List
import hashlib
import logging

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    Product, RetailerProduct, PriceRecord, MapRule, Violation
)
from app.services.alerts import AlertService

logger = logging.getLogger("priceguard.map_engine")


@dataclass
class ComparisonOutcome:
    retailer_product_id: int
    product_id: int
    retailer_id: int
    status: str  # compliant, violation, missing_price, invalid_price, stale_price
    map_price: Decimal
    effective_threshold: Decimal
    advertised_price: Optional[Decimal]
    price_difference: Decimal
    violation_percentage: Decimal
    severity: Optional[str]
    reason: str
    violation_id: Optional[int] = None


class MapViolationEngine:
    """
    Core MAP pricing compliance comparison engine.
    Independently testable, deterministic, rule-configurable, and idempotent.
    """

    @staticmethod
    def resolve_applicable_rule(db: Session, product: Product) -> Optional[MapRule]:
        """
        Resolve highest-precedence active MAP rule:
        1. Product-specific rule
        2. Brand-specific rule
        3. Category-specific rule
        4. Global default rule (product_id/brand/category all None)
        """
        active_rules = (
            db.query(MapRule)
            .filter(MapRule.is_active.is_(True))
            .order_by(MapRule.id.desc())
            .all()
        )
        for rule in active_rules:
            if rule.product_id == product.id:
                return rule
        for rule in active_rules:
            if rule.brand and rule.brand.lower() == product.brand.lower() and not rule.product_id:
                return rule
        for rule in active_rules:
            if rule.category and rule.category.lower() == product.category.lower() and not rule.product_id and not rule.brand:
                return rule
        for rule in active_rules:
            if not rule.product_id and not rule.brand and not rule.category:
                return rule
        return None

    @staticmethod
    def classify_severity(
        violation_pct: Decimal,
        minor_threshold: Decimal = Decimal("3.00"),
        major_threshold: Decimal = Decimal("10.00"),
    ) -> str:
        if violation_pct >= major_threshold:
            return "critical"
        if violation_pct >= minor_threshold:
            return "moderate"
        return "minor"

    @classmethod
    def evaluate_price_pair(
        cls,
        retailer_product_id: int,
        product_id: int,
        retailer_id: int,
        map_price: Decimal,
        advertised_price: Optional[Decimal],
        extracted_at: Optional[datetime] = None,
        is_valid: bool = True,
        grace_percentage: Decimal = Decimal("0.00"),
        minor_threshold_pct: Decimal = Decimal("3.00"),
        major_threshold_pct: Decimal = Decimal("10.00"),
        stale_after_hours: int = 48,
        reference_time: Optional[datetime] = None,
    ) -> ComparisonOutcome:
        """
        Pure, deterministic MAP comparison algorithm:
        - Checks missing, invalid, and stale records.
        - Computes effective threshold = MAP * (1 - grace_percentage / 100).
        - If advertised_price < effective_threshold:
            price_difference = map_price - advertised_price
            violation_percentage = ((map_price - advertised_price) / map_price) * 100
        """
        map_dec = Decimal(str(map_price)).quantize(Decimal("0.01"))
        grace_dec = Decimal(str(grace_percentage))
        effective_threshold = (
            map_dec * (Decimal("1.00") - (grace_dec / Decimal("100.00")))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if advertised_price is None:
            return ComparisonOutcome(
                retailer_product_id=retailer_product_id,
                product_id=product_id,
                retailer_id=retailer_id,
                status="missing_price",
                map_price=map_dec,
                effective_threshold=effective_threshold,
                advertised_price=None,
                price_difference=Decimal("0.00"),
                violation_percentage=Decimal("0.00"),
                severity=None,
                reason="No price record available for retailer listing.",
            )

        adv_dec = Decimal(str(advertised_price)).quantize(Decimal("0.01"))
        if not is_valid or adv_dec <= Decimal("0.00"):
            return ComparisonOutcome(
                retailer_product_id=retailer_product_id,
                product_id=product_id,
                retailer_id=retailer_id,
                status="invalid_price",
                map_price=map_dec,
                effective_threshold=effective_threshold,
                advertised_price=adv_dec,
                price_difference=Decimal("0.00"),
                violation_percentage=Decimal("0.00"),
                severity=None,
                reason="Extracted price failed validation or is non-positive.",
            )

        if extracted_at is not None:
            now = reference_time or datetime.now(timezone.utc)
            ts = extracted_at if extracted_at.tzinfo else extracted_at.replace(tzinfo=timezone.utc)
            if now - ts > timedelta(hours=stale_after_hours):
                return ComparisonOutcome(
                    retailer_product_id=retailer_product_id,
                    product_id=product_id,
                    retailer_id=retailer_id,
                    status="stale_price",
                    map_price=map_dec,
                    effective_threshold=effective_threshold,
                    advertised_price=adv_dec,
                    price_difference=Decimal("0.00"),
                    violation_percentage=Decimal("0.00"),
                    severity=None,
                    reason=f"Price record is older than {stale_after_hours}h threshold.",
                )

        if adv_dec < effective_threshold:
            diff = (map_dec - adv_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            pct = ((diff / map_dec) * Decimal("100.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            severity = cls.classify_severity(
                pct,
                minor_threshold=Decimal(str(minor_threshold_pct)),
                major_threshold=Decimal(str(major_threshold_pct)),
            )
            return ComparisonOutcome(
                retailer_product_id=retailer_product_id,
                product_id=product_id,
                retailer_id=retailer_id,
                status="violation",
                map_price=map_dec,
                effective_threshold=effective_threshold,
                advertised_price=adv_dec,
                price_difference=diff,
                violation_percentage=pct,
                severity=severity,
                reason=f"Advertised price {adv_dec} is {pct}% below MAP {map_dec}.",
            )

        return ComparisonOutcome(
            retailer_product_id=retailer_product_id,
            product_id=product_id,
            retailer_id=retailer_id,
            status="compliant",
            map_price=map_dec,
            effective_threshold=effective_threshold,
            advertised_price=adv_dec,
            price_difference=Decimal("0.00"),
            violation_percentage=Decimal("0.00"),
            severity=None,
            reason="Advertised price meets or exceeds MAP policy.",
        )

    @staticmethod
    def build_fingerprint(retailer_product_id: int, price_record_id: int, advertised_price: Decimal, map_price: Decimal) -> str:
        raw = f"rp:{retailer_product_id}|pr:{price_record_id}|adv:{advertised_price}|map:{map_price}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def run_detection_cycle(self, db: Session, retailer_product_ids: Optional[List[int]] = None) -> List[ComparisonOutcome]:
        """
        Evaluate latest PriceRecord for each active RetailerProduct,
        store deduplicated Violation rows, and trigger AlertService notifications.
        """
        query = db.query(RetailerProduct).filter(RetailerProduct.is_monitored.is_(True))
        if retailer_product_ids:
            query = query.filter(RetailerProduct.id.in_(retailer_product_ids))

        outcomes: List[ComparisonOutcome] = []
        alert_service = AlertService()

        for rp in query.all():
            product = rp.product
            if not product or not product.is_active:
                continue

            rule = self.resolve_applicable_rule(db, product)
            grace_pct = Decimal(str(rule.grace_percentage)) if rule else Decimal(str(settings.DEFAULT_GRACE_PERCENT))
            minor_pct = Decimal(str(rule.minor_threshold_pct)) if rule else Decimal("3.00")
            major_pct = Decimal(str(rule.major_threshold_pct)) if rule else Decimal("10.00")
            stale_hrs = rule.stale_after_hours if rule else settings.PRICE_STALE_HOURS
            should_alert = rule.alert_on_violation if rule else True

            latest_record = (
                db.query(PriceRecord)
                .filter(PriceRecord.retailer_product_id == rp.id)
                .order_by(PriceRecord.extracted_at.desc(), PriceRecord.id.desc())
                .first()
            )

            outcome = self.evaluate_price_pair(
                retailer_product_id=rp.id,
                product_id=product.id,
                retailer_id=rp.retailer_id,
                map_price=Decimal(str(product.map_price)),
                advertised_price=Decimal(str(latest_record.advertised_price)) if latest_record else None,
                extracted_at=latest_record.extracted_at if latest_record else None,
                is_valid=latest_record.is_valid if latest_record else False,
                grace_percentage=grace_pct,
                minor_threshold_pct=minor_pct,
                major_threshold_pct=major_pct,
                stale_after_hours=stale_hrs,
            )

            if outcome.status == "violation" and latest_record is not None:
                fp = self.build_fingerprint(
                    retailer_product_id=rp.id,
                    price_record_id=latest_record.id,
                    advertised_price=outcome.advertised_price,
                    map_price=outcome.map_price,
                )
                existing = db.query(Violation).filter(Violation.fingerprint == fp).first()
                if existing:
                    outcome.violation_id = existing.id
                else:
                    violation = Violation(
                        product_id=product.id,
                        retailer_id=rp.retailer_id,
                        retailer_product_id=rp.id,
                        price_record_id=latest_record.id,
                        map_price=outcome.map_price,
                        advertised_price=outcome.advertised_price,
                        price_difference=outcome.price_difference,
                        violation_percentage=outcome.violation_percentage,
                        severity=outcome.severity,
                        status="open",
                        fingerprint=fp,
                    )
                    db.add(violation)
                    db.flush()
                    outcome.violation_id = violation.id

                    if should_alert:
                        alert_service.dispatch_violation_alert(db, violation)

            outcomes.append(outcome)

        db.commit()
        return outcomes