import asyncio
from datetime import datetime, timezone, timedelta
from scraper import CFPScraper

class ScraperScheduler:
    def __init__(self, interval_hours=24.0):
        self.interval_hours = interval_hours
        self.is_running = False
        self.is_scraping = False
        self.last_run = None
        self.next_run = None
        self.current_uf = None
        self.current_tipo = None
        self.scraped_count = 0
        self.last_error = None
        self._task = None

    def start(self):
        if not self.is_running:
            self.is_running = True
            self.next_run = datetime.now(timezone.utc)
            self._task = asyncio.create_task(self._loop())

    def stop(self):
        if self.is_running:
            self.is_running = False
            if self._task:
                self._task.cancel()
                self._task = None

    def set_interval(self, hours: float):
        self.interval_hours = max(0.1, hours)
        self.next_run = datetime.now(timezone.utc) + timedelta(hours=self.interval_hours)

    async def _on_progress(self, regiao, tipo, count):
        self.current_uf = regiao
        self.current_tipo = tipo
        self.scraped_count = count

    async def run_once(self):
        if self.is_scraping:
            return False
            
        self.is_scraping = True
        self.last_error = None
        self.scraped_count = 0
        
        try:
            scraper = CFPScraper()
            total = await scraper.run_full_scrape(callback_progress=self._on_progress)
            self.scraped_count = total
            self.last_run = datetime.now(timezone.utc)
        except Exception as e:
            self.last_error = str(e)
        finally:
            self.is_scraping = False
            self.current_uf = None
            self.current_tipo = None
            self.next_run = datetime.now(timezone.utc) + timedelta(hours=self.interval_hours)
            
        return True

    async def _loop(self):
        while self.is_running:
            now = datetime.now(timezone.utc)
            if self.next_run and now >= self.next_run:
                await self.run_once()
            await asyncio.sleep(10)

    def get_status(self):
        return {
            "scheduler_active": self.is_running,
            "is_scraping_now": self.is_scraping,
            "interval_hours": self.interval_hours,
            "last_run": self.last_run.isoformat() if self.last_run else None,
            "next_run": self.next_run.isoformat() if self.next_run else None,
            "current_uf": self.current_uf,
            "current_tipo": self.current_tipo,
            "scraped_count": self.scraped_count,
            "last_error": self.last_error
        }
