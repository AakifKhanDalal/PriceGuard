from datetime import datetime, timezone
from email.message import EmailMessage
import hashlib
import logging
import smtplib
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Violation, Alert

logger = logging.getLogger("priceguard.alerts")


class AlertService:
    """Dashboard & optional SMTP email notification manager with deduplication."""

    @staticmethod
    def build_dedup_key(violation: Violation) -> str:
        day_bucket = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        raw = f"v:{violation.id}|rp:{violation.retailer_product_id}|day:{day_bucket}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def send_smtp_email(self, subject: str, body: str) -> bool:
        if not settings.SMTP_ENABLED:
            return False
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = settings.SMTP_USER
            msg["To"] = settings.ALERT_RECIPIENT_EMAIL
            msg.set_content(body)

            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
            return True
        except Exception as exc:
            logger.warning("SMTP dispatch skipped/failed: %s", exc)
            return False

    def dispatch_violation_alert(self, db: Session, violation: Violation) -> Alert:
        dedup_key = self.build_dedup_key(violation)
        existing = db.query(Alert).filter(Alert.dedup_key == dedup_key).first()
        if existing:
            return existing

        product_name = violation.product.name if violation.product else f"Product #{violation.product_id}"
        retailer_name = violation.retailer.name if violation.retailer else f"Retailer #{violation.retailer_id}"
        sym = settings.CURRENCY_SYMBOL

        title = f"[{violation.severity.upper()}] MAP Violation: {product_name} on {retailer_name}"
        message = (
            f"{retailer_name} listed {product_name} at {sym}{violation.advertised_price:,.2f} "
            f"against MAP {sym}{violation.map_price:,.2f} "
            f"(-{sym}{violation.price_difference:,.2f} / {violation.violation_percentage}% below MAP)."
        )

        email_sent = self.send_smtp_email(title, message)
        alert = Alert(
            violation_id=violation.id,
            channel="email+dashboard" if email_sent else "dashboard",
            severity=violation.severity,
            title=title,
            message=message,
            dedup_key=dedup_key,
            is_read=False,
            email_sent=email_sent,
        )
        db.add(alert)
        db.flush()
        return alert