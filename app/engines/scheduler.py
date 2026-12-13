import logging
from apscheduler.schedulers.background import BackgroundScheduler
from app.database import SessionLocal
from app.engines.collector import PriceCollectorEngine
from app.engines.map_engine import MapViolationEngine

logger = logging.getLogger("priceguard.scheduler")


class MonitoringScheduler:
    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self.interval_minutes = 60
        self.is_running = False

    def execute_pipeline(self):
        logger.info("Scheduled MAP monitoring pipeline started.")
        db = SessionLocal()
        try:
            collector = PriceCollectorEngine()
            collector.run_collection_job(db, job_type="scheduled")
            engine = MapViolationEngine()
            engine.run_detection_cycle(db)
            logger.info("Scheduled MAP monitoring pipeline completed.")
        except Exception as exc:
            logger.exception("Scheduled pipeline error: %s", exc)
        finally:
            db.close()

    def start(self, interval_minutes: int = 60):
        self.interval_minutes = interval_minutes
        if self.scheduler.get_job("map_monitor_job"):
            self.scheduler.remove_job("map_monitor_job")
        self.scheduler.add_job(
            self.execute_pipeline,
            "interval",
            minutes=interval_minutes,
            id="map_monitor_job",
            replace_existing=True,
        )
        if not self.scheduler.running:
            self.scheduler.start()
        self.is_running = True

    def stop(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
        self.is_running = False


monitoring_scheduler = MonitoringScheduler()