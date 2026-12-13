from typing import Optional, List
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import PriceRecord, ScrapingJob, ScrapingLog
from app.engines.collector import PriceCollectorEngine
from app.engines.map_engine import MapViolationEngine
from app.engines.scheduler import monitoring_scheduler

router = APIRouter(prefix="/api/monitoring", tags=["Price Collection & Monitoring"])


class RunScanRequest(BaseModel):
    retailer_product_ids: Optional[List[int]] = None
    run_detection: bool = True


class ScheduleConfigRequest(BaseModel):
    enabled: bool
    interval_minutes: int = 60


@router.post("/run")
def run_price_monitoring(payload: RunScanRequest, db: Session = Depends(get_db)):
    collector = PriceCollectorEngine()
    job = collector.run_collection_job(
        db=db,
        retailer_product_ids=payload.retailer_product_ids,
        job_type="manual",
    )

    outcomes = []
    if payload.run_detection:
        engine = MapViolationEngine()
        outcomes = engine.run_detection_cycle(db, retailer_product_ids=payload.retailer_product_ids)

    violations_found = sum(1 for o in outcomes if o.status == "violation")
    return {
        "job_id": job.id,
        "status": job.status,
        "total_targets": job.total_targets,
        "succeeded_count": job.succeeded_count,
        "failed_count": job.failed_count,
        "comparisons_evaluated": len(outcomes),
        "violations_detected": violations_found,
    }


@router.post("/detect")
def run_detection_only(db: Session = Depends(get_db)):
    engine = MapViolationEngine()
    outcomes = engine.run_detection_cycle(db)
    return {
        "evaluated": len(outcomes),
        "violations_detected": sum(1 for o in outcomes if o.status == "violation"),
        "outcomes": [
            {
                "retailer_product_id": o.retailer_product_id,
                "status": o.status,
                "map_price": float(o.map_price),
                "advertised_price": float(o.advertised_price) if o.advertised_price is not None else None,
                "price_difference": float(o.price_difference),
                "violation_percentage": float(o.violation_percentage),
                "severity": o.severity,
                "reason": o.reason,
            }
            for o in outcomes
        ],
    }


@router.get("/prices")
def list_recent_prices(limit: int = 50, db: Session = Depends(get_db)):
    rows = (
        db.query(PriceRecord)
        .order_by(PriceRecord.extracted_at.desc(), PriceRecord.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "product_sku": r.retailer_product.product.sku,
            "product_name": r.retailer_product.product.name,
            "retailer_name": r.retailer_product.retailer.name,
            "map_price": float(r.retailer_product.product.map_price),
            "advertised_price": float(r.advertised_price),
            "availability": r.availability,
            "data_origin": r.data_origin,
            "source_url": r.source_url,
            "extracted_at": r.extracted_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/logs")
def list_scraping_logs(limit: int = 50, db: Session = Depends(get_db)):
    logs = db.query(ScrapingLog).order_by(ScrapingLog.logged_at.desc(), ScrapingLog.id.desc()).limit(limit).all()
    jobs = db.query(ScrapingJob).order_by(ScrapingJob.started_at.desc()).limit(10).all()
    return {
        "jobs": [
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "total_targets": j.total_targets,
                "succeeded_count": j.succeeded_count,
                "failed_count": j.failed_count,
                "started_at": j.started_at.isoformat(),
            }
            for j in jobs
        ],
        "logs": [
            {
                "id": l.id,
                "job_id": l.scraping_job_id,
                "source_url": l.source_url,
                "http_status": l.http_status,
                "status": l.status,
                "raw_price_text": l.raw_price_text,
                "error_message": l.error_message,
                "duration_ms": l.duration_ms,
                "logged_at": l.logged_at.isoformat(),
            }
            for l in logs
        ],
    }


@router.get("/schedule")
def get_schedule_status():
    return {
        "is_running": monitoring_scheduler.is_running,
        "interval_minutes": monitoring_scheduler.interval_minutes,
    }


@router.post("/schedule")
def configure_schedule(payload: ScheduleConfigRequest):
    if payload.enabled:
        monitoring_scheduler.start(interval_minutes=payload.interval_minutes)
    else:
        monitoring_scheduler.stop()
    return {
        "is_running": monitoring_scheduler.is_running,
        "interval_minutes": monitoring_scheduler.interval_minutes,
    }