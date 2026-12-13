from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.analytics import AnalyticsService
from app.services.reports import ComplianceReportService

router = APIRouter(prefix="/api", tags=["Analytics & Reports"])


@router.get("/analytics/dashboard")
def get_dashboard_analytics(db: Session = Depends(get_db)):
    return AnalyticsService.get_dashboard_metrics(db)


@router.get("/reports/compliance")
def get_compliance_report(db: Session = Depends(get_db)):
    return ComplianceReportService.generate_executive_summary(db)


@router.get("/reports/violations.csv")
def download_violations_csv(db: Session = Depends(get_db)):
    csv_bytes = ComplianceReportService.export_csv_bytes(db)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=priceguard_violations_report.csv"},
    )