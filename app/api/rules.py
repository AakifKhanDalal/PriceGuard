from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import MapRule
from app.schemas import MapRuleCreate, MapRuleOut

router = APIRouter(prefix="/api/rules", tags=["MAP Rules"])


@router.get("", response_model=list[MapRuleOut])
def list_rules(db: Session = Depends(get_db)):
    return db.query(MapRule).order_by(MapRule.id.desc()).all()


@router.post("", response_model=MapRuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(payload: MapRuleCreate, db: Session = Depends(get_db)):
    rule = MapRule(**payload.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.query(MapRule).filter(MapRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    db.delete(rule)
    db.commit()