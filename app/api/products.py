import csv
import io
import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Product
from app.schemas import ProductCreate, ProductUpdate, ProductOut

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("", response_model=dict)
def list_products(
    search: Optional[str] = None,
    brand: Optional[str] = None,
    category: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(Product)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Product.name.ilike(like)) | (Product.sku.ilike(like)))
    if brand:
        q = q.filter(Product.brand.ilike(f"%{brand.strip()}%"))
    if category:
        q = q.filter(Product.category.ilike(f"%{category.strip()}%"))

    total = q.count()
    items = q.order_by(Product.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [ProductOut.model_validate(i).model_dump() for i in items],
    }


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    exists = db.query(Product).filter(Product.sku == payload.sku).first()
    if exists:
        raise HTTPException(status_code=409, detail=f"Product with SKU '{payload.sku}' already exists.")
    product = Product(**payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.put("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, payload: ProductUpdate, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(product, k, v)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    db.delete(product)
    db.commit()


@router.post("/import", status_code=status.HTTP_201_CREATED)
async def import_products(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw_bytes = await file.read()
    text = raw_bytes.decode("utf-8")
    filename = (file.filename or "").lower()

    rows = []
    if filename.endswith(".json"):
        parsed = json.loads(text)
        rows = parsed if isinstance(parsed, list) else parsed.get("products", [])
    elif filename.endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
    else:
        raise HTTPException(status_code=400, detail="Only .csv and .json files are supported.")

    created, updated, errors = 0, 0, []
    for idx, row in enumerate(rows, start=1):
        try:
            validated = ProductCreate(
                sku=row["sku"],
                name=row["name"],
                brand=row.get("brand", "Generic"),
                category=row.get("category", "General"),
                map_price=float(row["map_price"]),
                currency=row.get("currency", "INR"),
                description=row.get("description"),
            )
            existing = db.query(Product).filter(Product.sku == validated.sku).first()
            if existing:
                existing.name = validated.name
                existing.brand = validated.brand
                existing.category = validated.category
                existing.map_price = validated.map_price
                existing.description = validated.description
                updated += 1
            else:
                db.add(Product(**validated.model_dump()))
                created += 1
        except Exception as exc:
            errors.append({"row": idx, "error": str(exc)})

    db.commit()
    return {"created": created, "updated": updated, "errors": errors}