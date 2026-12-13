from datetime import datetime, timezone, timedelta
from decimal import Decimal
from app.engines.map_engine import MapViolationEngine
from app.models import Product, Retailer, RetailerProduct, PriceRecord


def test_below_map_violation_calculation():
    """Verify exact prompt example: MAP ₹60,000 vs ₹57,000 => ₹3,000 diff, 5.00% violation."""
    outcome = MapViolationEngine.evaluate_price_pair(
        retailer_product_id=1,
        product_id=1,
        retailer_id=1,
        map_price=Decimal("60000.00"),
        advertised_price=Decimal("57000.00"),
    )
    assert outcome.status == "violation"
    assert outcome.price_difference == Decimal("3000.00")
    assert outcome.violation_percentage == Decimal("5.00")
    assert outcome.severity == "moderate"


def test_exact_map_price_compliance():
    outcome = MapViolationEngine.evaluate_price_pair(
        retailer_product_id=1,
        product_id=1,
        retailer_id=1,
        map_price=Decimal("60000.00"),
        advertised_price=Decimal("60000.00"),
    )
    assert outcome.status == "compliant"
    assert outcome.price_difference == Decimal("0.00")
    assert outcome.severity is None


def test_above_map_price_compliance():
    outcome = MapViolationEngine.evaluate_price_pair(
        retailer_product_id=1,
        product_id=1,
        retailer_id=1,
        map_price=Decimal("60000.00"),
        advertised_price=Decimal("62500.00"),
    )
    assert outcome.status == "compliant"
    assert outcome.violation_percentage == Decimal("0.00")


def test_missing_and_invalid_and_stale_prices():
    missing = MapViolationEngine.evaluate_price_pair(1, 1, 1, Decimal("10000"), None)
    assert missing.status == "missing_price"

    invalid = MapViolationEngine.evaluate_price_pair(1, 1, 1, Decimal("10000"), Decimal("-50"))
    assert invalid.status == "invalid_price"

    old_ts = datetime.now(timezone.utc) - timedelta(hours=72)
    stale = MapViolationEngine.evaluate_price_pair(
        1, 1, 1, Decimal("10000"), Decimal("9000"),
        extracted_at=old_ts, stale_after_hours=48
    )
    assert stale.status == "stale_price"


def test_duplicate_violation_prevention(db_session):
    p = Product(sku="TEST-SKU-1", name="Test Item", brand="BrandX", category="Cat1", map_price=Decimal("10000.00"))
    r = Retailer(name="RetailerX", base_url="https://rx.example.com")
    db_session.add_all([p, r])
    db_session.flush()

    rp = RetailerProduct(product_id=p.id, retailer_id=r.id, retailer_sku="RX-1", product_url="https://rx.example.com/1")
    db_session.add(rp)
    db_session.flush()

    pr = PriceRecord(
        retailer_product_id=rp.id,
        advertised_price=Decimal("8500.00"),
        source_url=rp.product_url,
        data_origin="fixture",
        is_valid=True,
    )
    db_session.add(pr)
    db_session.commit()

    engine = MapViolationEngine()
    first_run = engine.run_detection_cycle(db_session)
    second_run = engine.run_detection_cycle(db_session)

    assert first_run[0].violation_id == second_run[0].violation_id