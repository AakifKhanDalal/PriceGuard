from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Violation, ViolationReview
from app.schemas import ViolationOut, ViolationReviewCreate, ViolationReviewOut

router = APIRouter(prefix="/api/violations", tags=["Violations"])


def _serialize_violation(v: Violation) -> ViolationOut:
    return ViolationOut(
        id=v.id,
        product_id=v.product_id,
        retailer_id=v.retailer_id,
        retailer_product_id=v.retailer_product_id,
        price_record_id=v.price_record_id,
        product_sku=v.product.sku,
        product_name=v.product.name,
        retailer_name=v.retailer.name,
        source_url=v.retailer_product.product_url,
        map_price=float(v.map_price),
        advertised_price=float(v.advertised_price),
        price_difference=float(v.price_difference),
        violation_percentage=float(v.violation_percentage),
        severity=v.severity,
        status=v.status,
        detected_at=v.detected_at,
        reviews=[ViolationReviewOut.model_validate(r) for r in v.reviews],
    )


@router.get("", response_model=list[ViolationOut])
def list_violations(
    retailer_id: Optional[int] = None,
    product_id: Optional[int] = None,
    severity: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Violation)
    if retailer_id:
        q = q.filter(Violation.retailer_id == retailer_id)
    if product_id:
        q = q.filter(Violation.product_id == product_id)
    if severity:
        q = q.filter(Violation.severity == severity)
    if status_filter:
        q = q.filter(Violation.status == status_filter)

    rows = q.order_by(Violation.detected_at.desc(), Violation.id.desc()).all()
    return [_serialize_violation(v) for v in rows]


@router.post("/{violation_id}/review", response_model=ViolationOut, status_code=status.HTTP_201_CREATED)
def add_violation_review(
    violation_id: int,
    payload: ViolationReviewCreate,
    db: Session = Depends(get_db),
):
    violation = db.query(Violation).filter(Violation.id == violation_id).first()
    if not violation:
        raise HTTPException(status_code=404, detail="Violation not found.")

    violation.status = payload.status
    review = ViolationReview(
        violation_id=violation.id,
        reviewer_name=payload.reviewer_name,
        action_taken=payload.action_taken,
        notes=payload.notes,
    )
    db.add(review)
    db.commit()
    db.refresh(violation)
    return _serialize_violation(violation)