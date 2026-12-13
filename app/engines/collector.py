from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional, List
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import re
import time

import requests
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.config import settings
from app.models import RetailerProduct, PriceRecord, ScrapingJob, ScrapingLog

logger = logging.getLogger("priceguard.collector")

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"
PRICE_CLEAN_REGEX = re.compile(r"[^\d.]")
PRICE_EXTRACT_REGEX = re.compile(r"(?:₹|INR|Rs\.?|\$|€)?\s*([0-9]{1,3}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)")


@dataclass
class ExtractionResult:
    success: bool
    retailer_product_id: int
    source_url: str
    extracted_title: Optional[str] = None
    advertised_price: Optional[Decimal] = None
    raw_price_text: Optional[str] = None
    availability: str = "Unknown"
    http_status: Optional[int] = None
    data_origin: str = "fixture"
    error_message: Optional[str] = None
    duration_ms: int = 0


class PriceCollectorEngine:
    """
    Reusable, compliant HTTP & HTML fixture price extraction engine.
    Respects retailer monitoring status, timeouts, standard User-Agent headers,
    and distinguishes deterministic local HTML fixtures from live HTTP requests.
    """

    def __init__(self, timeout: int = None, user_agent: str = None):
        self.timeout = timeout or settings.REQUEST_TIMEOUT_SECONDS
        self.user_agent = user_agent or settings.USER_AGENT
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
        })

    @staticmethod
    def parse_price_value(raw_text: Optional[str]) -> Optional[Decimal]:
        """Extract and validate a positive numeric price from formatted currency strings."""
        if not raw_text or not isinstance(raw_text, str):
            return None

        match = PRICE_EXTRACT_REGEX.search(raw_text.strip())
        if not match:
            return None

        numeric_str = PRICE_CLEAN_REGEX.sub("", match.group(1))
        if not numeric_str or numeric_str.count(".") > 1:
            return None

        try:
            value = Decimal(numeric_str).quantize(Decimal("0.01"))
            if value <= Decimal("0.00") or value > Decimal("100000000.00"):
                return None
            return value
        except InvalidOperation:
            return None

    def parse_html(
        self,
        html_content: str,
        price_selector: str = ".product-price",
        availability_selector: str = ".stock-status",
        retailer_sku: Optional[str] = None,
    ) -> tuple[Optional[str], Optional[Decimal], Optional[str], str]:
        """Parse product title, price, raw text, and availability using BeautifulSoup."""
        soup = BeautifulSoup(html_content, "lxml")

        # If fixture contains multiple product cards, scope by data-sku if present
        container = soup
        if retailer_sku:
            scoped = soup.select_one(f'[data-retailer-sku="{retailer_sku}"]')
            if scoped:
                container = scoped

        title_el = container.select_one(".product-title") or container.select_one("h1") or soup.title
        title = title_el.get_text(strip=True) if title_el else None

        price_el = container.select_one(price_selector) if price_selector else None
        if not price_el:
            price_el = container.select_one("[data-price]") or container.select_one(".price")

        raw_price = None
        if price_el:
            raw_price = price_el.get("data-price") or price_el.get_text(" ", strip=True)

        parsed_price = self.parse_price_value(raw_price)

        avail_el = container.select_one(availability_selector) if availability_selector else None
        availability = avail_el.get_text(strip=True) if avail_el else "In Stock"

        return title, parsed_price, raw_price, availability

    def extract_single(
        self,
        rp_id: int,
        product_url: str,
        retailer_sku: str,
        fixture_file: Optional[str],
        price_selector: str,
        availability_selector: str,
    ) -> ExtractionResult:
        """Fetch either a local HTML fixture or an approved public URL and extract price."""
        start = time.perf_counter()

        try:
            if fixture_file:
                fixture_path = FIXTURES_DIR / fixture_file
                if not fixture_path.exists():
                    elapsed = int((time.perf_counter() - start) * 1000)
                    return ExtractionResult(
                        success=False,
                        retailer_product_id=rp_id,
                        source_url=product_url,
                        data_origin="fixture",
                        error_message=f"Fixture file not found: {fixture_file}",
                        duration_ms=elapsed,
                    )
                html_content = fixture_path.read_text(encoding="utf-8")
                http_status = 200
                origin = "fixture"
            else:
                response = self.session.get(product_url, timeout=self.timeout)
                http_status = response.status_code
                origin = "live_http"
                if response.status_code >= 400:
                    elapsed = int((time.perf_counter() - start) * 1000)
                    return ExtractionResult(
                        success=False,
                        retailer_product_id=rp_id,
                        source_url=product_url,
                        http_status=http_status,
                        data_origin=origin,
                        error_message=f"HTTP {http_status} returned by permitted endpoint",
                        duration_ms=elapsed,
                    )
                html_content = response.text

            title, price, raw_price, availability = self.parse_html(
                html_content=html_content,
                price_selector=price_selector,
                availability_selector=availability_selector,
                retailer_sku=retailer_sku,
            )
            elapsed = int((time.perf_counter() - start) * 1000)

            if price is None:
                return ExtractionResult(
                    success=False,
                    retailer_product_id=rp_id,
                    source_url=product_url,
                    extracted_title=title,
                    raw_price_text=raw_price,
                    availability=availability,
                    http_status=http_status,
                    data_origin=origin,
                    error_message="Extracted price missing or failed numeric validation",
                    duration_ms=elapsed,
                )

            return ExtractionResult(
                success=True,
                retailer_product_id=rp_id,
                source_url=product_url,
                extracted_title=title,
                advertised_price=price,
                raw_price_text=raw_price,
                availability=availability,
                http_status=http_status,
                data_origin=origin,
                duration_ms=elapsed,
            )

        except requests.Timeout:
            elapsed = int((time.perf_counter() - start) * 1000)
            return ExtractionResult(
                success=False,
                retailer_product_id=rp_id,
                source_url=product_url,
                data_origin="live_http",
                error_message=f"Request timed out after {self.timeout}s",
                duration_ms=elapsed,
            )
        except requests.RequestException as exc:
            elapsed = int((time.perf_counter() - start) * 1000)
            return ExtractionResult(
                success=False,
                retailer_product_id=rp_id,
                source_url=product_url,
                data_origin="live_http",
                error_message=f"HTTP request error: {str(exc)}",
                duration_ms=elapsed,
            )

    def run_collection_job(
        self,
        db: Session,
        retailer_product_ids: Optional[List[int]] = None,
        job_type: str = "manual",
    ) -> ScrapingJob:
        """
        Execute concurrent permitted extractions via ThreadPoolExecutor,
        persist PriceRecord and ScrapingLog entries inside a clean DB transaction.
        """
        query = db.query(RetailerProduct).filter(RetailerProduct.is_monitored.is_(True))
        if retailer_product_ids:
            query = query.filter(RetailerProduct.id.in_(retailer_product_ids))

        targets = [
            rp for rp in query.all()
            if rp.retailer and rp.retailer.monitoring_status == "active"
            and rp.product and rp.product.is_active
        ]

        job = ScrapingJob(
            job_type=job_type,
            status="running",
            total_targets=len(targets),
            started_at=datetime.now(timezone.utc),
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        if not targets:
            job.status = "completed"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            return job

        task_specs = [
            {
                "rp_id": rp.id,
                "product_url": rp.product_url,
                "retailer_sku": rp.retailer_sku,
                "fixture_file": rp.fixture_file,
                "price_selector": rp.retailer.price_selector or ".product-price",
                "availability_selector": rp.retailer.availability_selector or ".stock-status",
            }
            for rp in targets
        ]

        results: List[ExtractionResult] = []
        workers = min(settings.MAX_SCRAPE_WORKERS, max(1, len(task_specs)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(self.extract_single, **spec) for spec in task_specs]
            for future in as_completed(futures):
                results.append(future.result())

        now = datetime.now(timezone.utc)
        succeeded = 0
        failed = 0
        rp_map = {rp.id: rp for rp in targets}

        for res in results:
            rp = rp_map[res.retailer_product_id]
            rp.last_checked_at = now

            if res.success and res.advertised_price is not None:
                succeeded += 1
                record = PriceRecord(
                    retailer_product_id=rp.id,
                    scraping_job_id=job.id,
                    extracted_title=res.extracted_title or rp.product.name,
                    advertised_price=res.advertised_price,
                    currency=rp.product.currency,
                    availability=res.availability,
                    source_url=res.source_url,
                    data_origin=res.data_origin,
                    is_valid=True,
                    extracted_at=now,
                )
                db.add(record)

                db.add(ScrapingLog(
                    scraping_job_id=job.id,
                    retailer_product_id=rp.id,
                    source_url=res.source_url,
                    http_status=res.http_status,
                    status="success",
                    raw_price_text=res.raw_price_text,
                    duration_ms=res.duration_ms,
                    logged_at=now,
                ))
            else:
                failed += 1
                db.add(ScrapingLog(
                    scraping_job_id=job.id,
                    retailer_product_id=rp.id,
                    source_url=res.source_url,
                    http_status=res.http_status,
                    status="failed",
                    raw_price_text=res.raw_price_text,
                    error_message=res.error_message,
                    duration_ms=res.duration_ms,
                    logged_at=now,
                ))

        job.succeeded_count = succeeded
        job.failed_count = failed
        job.status = "completed"
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(job)
        return job