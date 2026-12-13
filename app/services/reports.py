import io
import pandas as pd
import numpy as np
from sqlalchemy.orm import Session
from app.models import Violation, Product


class ComplianceReportService:
    """Generates tabular summaries, CSV exports, and JSON reports using Pandas & NumPy."""

    @staticmethod
    def build_violations_dataframe(db: Session) -> pd.DataFrame:
        violations = db.query(Violation).order_by(Violation.detected_at.desc()).all()
        if not violations:
            return pd.DataFrame(columns=[
                "violation_id", "sku", "product_name", "brand", "category",
                "retailer", "map_price", "advertised_price", "price_difference",
                "violation_percentage", "severity", "status", "source_url", "detected_at"
            ])

        rows = []
        for v in violations:
            rows.append({
                "violation_id": v.id,
                "sku": v.product.sku,
                "product_name": v.product.name,
                "brand": v.product.brand,
                "category": v.product.category,
                "retailer": v.retailer.name,
                "map_price": float(v.map_price),
                "advertised_price": float(v.advertised_price),
                "price_difference": float(v.price_difference),
                "violation_percentage": float(v.violation_percentage),
                "severity": v.severity,
                "status": v.status,
                "source_url": v.retailer_product.product_url,
                "detected_at": v.detected_at.isoformat(),
            })
        return pd.DataFrame(rows)

    @classmethod
    def generate_executive_summary(cls, db: Session) -> dict:
        df = cls.build_violations_dataframe(db)
        total_products = db.query(Product).count()

        if df.empty:
            return {
                "total_products": total_products,
                "total_violations": 0,
                "mean_violation_pct": 0.0,
                "median_violation_pct": 0.0,
                "max_price_drop": 0.0,
                "by_retailer": [],
                "by_category": [],
                "records": [],
            }

        pct_arr = df["violation_percentage"].to_numpy(dtype=float)
        diff_arr = df["price_difference"].to_numpy(dtype=float)

        by_retailer = (
            df.groupby("retailer", as_index=False)
            .agg(
                violation_count=("violation_id", "count"),
                avg_violation_pct=("violation_percentage", "mean"),
                total_price_erosion=("price_difference", "sum"),
            )
            .round(2)
            .to_dict(orient="records")
        )

        by_category = (
            df.groupby("category", as_index=False)
            .agg(
                violation_count=("violation_id", "count"),
                avg_violation_pct=("violation_percentage", "mean"),
            )
            .round(2)
            .to_dict(orient="records")
        )

        return {
            "total_products": total_products,
            "total_violations": int(len(df)),
            "mean_violation_pct": round(float(np.mean(pct_arr)), 2),
            "median_violation_pct": round(float(np.median(pct_arr)), 2),
            "max_price_drop": round(float(np.max(diff_arr)), 2),
            "by_retailer": by_retailer,
            "by_category": by_category,
            "records": df.to_dict(orient="records"),
        }

    @classmethod
    def export_csv_bytes(cls, db: Session) -> bytes:
        df = cls.build_violations_dataframe(db)
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        return buf.getvalue().encode("utf-8")