from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models import (
    Product, Retailer, RetailerProduct, MapRule, PriceRecord
)
from app.engines.map_engine import MapViolationEngine


def seed_initial_data(db: Session) -> None:
    """Populate realistic catalog, retailers, HTML fixture links, and initial MAP evaluation."""
    if db.query(Product).count() > 0:
        return

    products = [
        Product(
            sku="LAP-PRO-15",
            name="Laptop A ProBook 15",
            brand="AeroTech",
            category="Laptops",
            map_price=Decimal("60000.00"),
            currency="INR",
            description="15.6-inch FHD Ultrabook, 16GB RAM, 512GB NVMe SSD",
        ),
        Product(
            sku="AUD-ANC-900",
            name="StudioPulse ANC Headphones",
            brand="SonicWave",
            category="Audio",
            map_price=Decimal("14999.00"),
            currency="INR",
            description="Wireless Hybrid Active Noise Cancelling Over-Ear Headphones",
        ),
        Product(
            sku="MON-4K-27",
            name="VisionPro 27-inch 4K IPS Monitor",
            brand="AeroTech",
            category="Monitors",
            map_price=Decimal("28500.00"),
            currency="INR",
            description="27-inch UHD 3840x2160 Color-Calibrated USB-C Display",
        ),
        Product(
            sku="CAM-MIR-X2",
            name="Lumina X2 Mirrorless Camera Kit",
            brand="OptiCore",
            category="Cameras",
            map_price=Decimal("74000.00"),
            currency="INR",
            description="24.2MP APS-C Mirrorless Body with 18-55mm OSS Lens",
        ),
    ]
    db.add_all(products)
    db.flush()

    retailers = [
        Retailer(
            name="MegaMart Online",
            base_url="https://megamart-partner.example.com",
            monitoring_status="active",
            price_selector=".product-price",
            availability_selector=".stock-status",
        ),
        Retailer(
            name="ElectroHub India",
            base_url="https://electrohub-partner.example.com",
            monitoring_status="active",
            price_selector=".offer-price",
            availability_selector=".availability-badge",
        ),
        Retailer(
            name="ValueKart Retail",
            base_url="https://valuekart-partner.example.com",
            monitoring_status="active",
            price_selector=".selling-price",
            availability_selector=".stock-label",
        ),
    ]
    db.add_all(retailers)
    db.flush()

    links = [
        # Laptop A: MAP ₹60,000 -> MegaMart lists ₹57,000 (5% violation!)
        RetailerProduct(
            product_id=products[0].id,
            retailer_id=retailers[0].id,
            retailer_sku="MM-LAP-001",
            product_url="https://megamart-partner.example.com/p/MM-LAP-001",
            fixture_file="retailer_amazon_mock.html",
        ),
        # Laptop A: ElectroHub lists ₹60,000 (Exact MAP compliant)
        RetailerProduct(
            product_id=products[0].id,
            retailer_id=retailers[1].id,
            retailer_sku="EH-LAP-15",
            product_url="https://electrohub-partner.example.com/p/EH-LAP-15",
            fixture_file="retailer_flipkart_mock.html",
        ),
        # Headphones: MAP ₹14,999 -> ValueKart lists ₹12,749 (15% critical violation!)
        RetailerProduct(
            product_id=products[1].id,
            retailer_id=retailers[2].id,
            retailer_sku="VK-ANC-900",
            product_url="https://valuekart-partner.example.com/p/VK-ANC-900",
            fixture_file="retailer_croma_mock.html",
        ),
        # Monitor: MAP ₹28,500 -> MegaMart lists ₹28,999 (Above MAP compliant)
        RetailerProduct(
            product_id=products[2].id,
            retailer_id=retailers[0].id,
            retailer_sku="MM-MON-27",
            product_url="https://megamart-partner.example.com/p/MM-MON-27",
            fixture_file="retailer_amazon_mock.html",
        ),
        # Camera: MAP ₹74,000 -> ElectroHub lists ₹71,500 (3.38% moderate violation!)
        RetailerProduct(
            product_id=products[3].id,
            retailer_id=retailers[1].id,
            retailer_sku="EH-CAM-X2",
            product_url="https://electrohub-partner.example.com/p/EH-CAM-X2",
            fixture_file="retailer_flipkart_mock.html",
        ),
    ]
    db.add_all(links)
    db.flush()

    global_rule = MapRule(
        name="Standard National MAP Policy 2026",
        grace_percentage=Decimal("0.00"),
        minor_threshold_pct=Decimal("3.00"),
        major_threshold_pct=Decimal("10.00"),
        stale_after_hours=48,
        alert_on_violation=True,
        is_active=True,
    )
    db.add(global_rule)

    # Seed baseline observations tagged clearly as 'sample_seed'
    seed_prices = [
        (links[0], Decimal("57000.00"), "In Stock"),
        (links[1], Decimal("60000.00"), "In Stock"),
        (links[2], Decimal("12749.00"), "In Stock"),
        (links[3], Decimal("28999.00"), "In Stock"),
        (links[4], Decimal("71500.00"), "Limited Stock"),
    ]
    now = datetime.now(timezone.utc)
    for rp, price, avail in seed_prices:
        rp.last_checked_at = now
        db.add(PriceRecord(
            retailer_product_id=rp.id,
            extracted_title=rp.product.name,
            advertised_price=price,
            currency="INR",
            availability=avail,
            source_url=rp.product_url,
            data_origin="sample_seed",
            is_valid=True,
            extracted_at=now,
        ))
    db.commit()

    engine = MapViolationEngine()
    engine.run_detection_cycle(db)