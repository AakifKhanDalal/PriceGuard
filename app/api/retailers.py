from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Retailer, RetailerProduct, Product, PriceRecord
from app.schemas import (
    RetailerCreate, RetailerUpdate, RetailerOut,
    RetailerProductCreate, RetailerProductOut
)
from app.engines.map_engine import MapViolationEngine
from decimal import Decimal

router = APIRouter(prefix="/api/retailers", tags=["Retailers"])


@router.get("", response_model=list[RetailerOut])
def list_retailers(db: Session = Depends(get_db)):
    return db.query(Retailer).order_by(Retailer.id.asc()).all()


@router.post("", response_model=RetailerOut, status_code=status.HTTP_201_CREATED)
def create_retailer(payload: RetailerCreate, db: Session = Depends(get_db)):
    if db.query(Retailer).filter(Retailer.name == payload.name).first():
        raise HTTPException(status_code=409, detail="Retailer name already exists.")
    retailer = Retailer(**payload.model_dump())
    db.add(retailer)
    db.commit()
    db.refresh(retailer)
    return retailer


@router.put("/{retailer_id}", response_model=RetailerOut)
def update_retailer(retailer_id: int, payload: RetailerUpdate, db: Session = Depends(get_db)):
    retailer = db.query(Retailer).filter(Retailer.id == retailer_id).first()
    if not retailer:
        raise HTTPException(status_code=404, detail="Retailer not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(retailer, k, v)
    db.commit()
    db.refresh(retailer)
    return retailer


@router.delete("/{retailer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_retailer(retailer_id: int, db: Session = Depends(get_db)):
    retailer = db.query(Retailer).filter(Retailer.id == retailer_id).first()
    if not retailer:
        raise HTTPException(status_code=404, detail="Retailer not found.")
    db.delete(retailer)
    db.commit()


@router.get("/associations", response_model=list[RetailerProductOut])
def list_associations(db: Session = Depends(get_db)):
    links = db.query(RetailerProduct).order_by(RetailerProduct.id.desc()).all()
    results = []
    for rp in links:
        latest = (
            db.query(PriceRecord)
            .filter(PriceRecord.retailer_product_id == rp.id)
            .order_by(PriceRecord.extracted_at.desc(), PriceRecord.id.desc())
            .first()
        )
        outcome = MapViolationEngine.evaluate_price_pair(
            retailer_product_id=rp.id,
            product_id=rp.product_id,
            retailer_id=rp.retailer_id,
            map_price=Decimal(str(rp.product.map_price)),
            advertised_price=Decimal(str(latest.advertised_price)) if latest else None,
            extracted_at=latest.extracted_at if latest else None,
            is_valid=latest.is_valid if latest else False,
        )
        results.append(RetailerProductOut(
            id=rp.id,
            product_id=rp.product_id,
            retailer_id=rp.retailer_id,
            retailer_sku=rp.retailer_sku,
            product_url=rp.product_url,
            fixture_file=rp.fixture_file,
            is_monitored=rp.is_monitored,
            last_checked_at=rp.last_checked_at,
            product_name=rp.product.name,
            product_sku=rp.product.sku,
            map_price=float(rp.product.map_price),
            retailer_name=rp.retailer.name,
            latest_price=float(latest.advertised_price) if latest else None,
            latest_origin=latest.data_origin if latest else None,
            compliance_status=outcome.status,
        ))
    return results


@router.post("/associations", response_model=RetailerProductOut, status_code=status.HTTP_201_CREATED)
def create_association(payload: RetailerProductCreate, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == payload.product_id).first()
    retailer = db.query(Retailer).filter(Retailer.id == payload.retailer_id).first()
    if not product or not retailer:
        raise HTTPException(status_code=404, detail="Product or Retailer not found.")

    dup = (
        db.query(RetailerProduct)
        .filter(
            RetailerProduct.product_id == payload.product_id,
            RetailerProduct.retailer_id == payload.retailer_id,
        )
        .first()
    )
    if dup:
        raise HTTPException(status_code=409, detail="Product is already linked to this retailer.")

    rp = RetailerProduct(**payload.model_dump())
    db.add(rp)
    db.commit()
    db.refresh(rp)
    return RetailerProductOut(
        id=rp.id,
        product_id=rp.product_id,
        retailer_id=rp.retailer_id,
        retailer_sku=rp.retailer_sku,
        product_url=rp.product_url,
        fixture_file=rp.fixture_file,
        is_monitored=rp.is_monitored,
        last_checked_at=rp.last_checked_at,
        product_name=product.name,
        product_sku=product.sku,
        map_price=float(product.map_price),
        retailer_name=retailer.name,
        compliance_status="missing_price",
    )