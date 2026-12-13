from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models import (
    Product, Retailer, RetailerProduct, PriceRecord, Violation
)


class AnalyticsService:
    """Database-driven KPI & chart series aggregator."""

    @staticmethod
    def get_dashboard_metrics(db: Session) -> dict:
        total_products = db.query(func.count(Product.id)).filter(Product.is_active.is_(True)).scalar() or 0
        total_retailers = db.query(func.count(Retailer.id)).scalar() or 0
        total_links = db.query(func.count(RetailerProduct.id)).filter(RetailerProduct.is_monitored.is_(True)).scalar() or 0

        open_violations = (
            db.query(func.count(Violation.id))
            .filter(Violation.status.in_(["open", "under_review"]))
            .scalar()
            or 0
        )
        total_violations = db.query(func.count(Violation.id)).scalar() or 0

        violating_product_ids = {
            row[0]
            for row in db.query(Violation.product_id)
            .filter(Violation.status.in_(["open", "under_review"]))
            .distinct()
            .all()
        }
        compliant_products = max(0, total_products - len(violating_product_ids))
        violation_pct = round((len(violating_product_ids) / total_products) * 100, 2) if total_products > 0 else 0.0

        # Most frequently violating retailers
        retailer_breakdown_rows = (
            db.query(
                Retailer.name,
                func.count(Violation.id).label("violation_count"),
                func.avg(Violation.violation_percentage).label("avg_drop_pct"),
            )
            .join(Violation, Violation.retailer_id == Retailer.id)
            .group_by(Retailer.id, Retailer.name)
            .order_by(func.count(Violation.id).desc())
            .all()
        )
        top_violating_retailers = [
            {
                "retailer": r.name,
                "violations": int(r.violation_count),
                "avg_violation_pct": round(float(r.avg_drop_pct or 0), 2),
            }
            for r in retailer_breakdown_rows
        ]

        # Price comparison across products (MAP vs lowest observed retailer price)
        products = db.query(Product).filter(Product.is_active.is_(True)).limit(10).all()
        price_comparison = []
        for p in products:
            latest_prices = []
            for link in p.retailer_links:
                rec = (
                    db.query(PriceRecord)
                    .filter(PriceRecord.retailer_product_id == link.id, PriceRecord.is_valid.is_(True))
                    .order_by(PriceRecord.extracted_at.desc(), PriceRecord.id.desc())
                    .first()
                )
                if rec:
                    latest_prices.append(float(rec.advertised_price))
            lowest_market = min(latest_prices) if latest_prices else float(p.map_price)
            price_comparison.append({
                "sku": p.sku,
                "name": p.name,
                "map_price": float(p.map_price),
                "lowest_advertised_price": lowest_market,
            })

        # Violation trends grouped by date
        all_violations = db.query(Violation).order_by(Violation.detected_at.asc()).all()
        trend_map = {}
        for v in all_violations:
            day_str = v.detected_at.strftime("%Y-%m-%d")
            trend_map[day_str] = trend_map.get(day_str, 0) + 1
        violation_trends = [{"date": k, "count": val} for k, val in trend_map.items()]

        # Recent violations
        recent_rows = (
            db.query(Violation)
            .order_by(Violation.detected_at.desc(), Violation.id.desc())
            .limit(8)
            .all()
        )
        recent_violations = [
            {
                "id": v.id,
                "sku": v.product.sku,
                "product_name": v.product.name,
                "retailer_name": v.retailer.name,
                "map_price": float(v.map_price),
                "advertised_price": float(v.advertised_price),
                "price_difference": float(v.price_difference),
                "violation_percentage": float(v.violation_percentage),
                "severity": v.severity,
                "status": v.status,
                "detected_at": v.detected_at.isoformat(),
            }
            for v in recent_rows
        ]

        return {
            "kpis": {
                "total_monitored_products": total_products,
                "total_monitored_retailers": total_retailers,
                "total_tracked_listings": total_links,
                "active_violations": open_violations,
                "total_historical_violations": total_violations,
                "compliant_products": compliant_products,
                "violation_rate_pct": violation_pct,
            },
            "top_violating_retailers": top_violating_retailers,
            "price_comparison": price_comparison,
            "violation_trends": violation_trends,
            "recent_violations": recent_violations,
        }