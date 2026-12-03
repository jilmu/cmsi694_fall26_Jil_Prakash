"""BaseScraper: Playwright management, rate limiting, retry, robots.txt."""
import asyncio
import logging
import time
from abc import ABC, abstractmethod
from typing import Any, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from config import settings

logger = logging.getLogger(__name__)

try:
    from playwright.async_api import (
        Browser,
        BrowserContext,
        Page,
        async_playwright,
    )
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning("Playwright not available — scraping will use httpx fallback")


class RateLimiter:
    """Simple token-bucket rate limiter."""

    def __init__(self, delay_seconds: float = 2.0) -> None:
        self._delay = delay_seconds
        self._last_call: float = 0.0

    async def wait(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_call
        if elapsed < self._delay:
            await asyncio.sleep(self._delay - elapsed)
        self._last_call = time.monotonic()


class RobotsTxtCache:
    """Cache robots.txt parsers to avoid repeated fetches."""

    def __init__(self) -> None:
        self._cache: dict[str, RobotFileParser] = {}

    def _base_url(self, url: str) -> str:
        parsed = urlparse(url)
        return f"{parsed.scheme}://{parsed.netloc}"

    async def can_fetch(self, url: str, user_agent: str = "*") -> bool:
        base = self._base_url(url)
        if base not in self._cache:
            robots_url = f"{base}/robots.txt"
            rp = RobotFileParser(robots_url)
            try:
                async with httpx.AsyncClient(timeout=10) as client:
                    resp = await client.get(robots_url, follow_redirects=True)
                    rp.parse(resp.text.splitlines())
            except Exception:
                # If robots.txt is unreachable, assume allowed
                rp.allow_all = True
            self._cache[base] = rp
        return self._cache[base].can_fetch(user_agent, url)


class BaseScraper(ABC):
    """
    Abstract base class for all country scraper agents.

    Provides:
    - Playwright browser management
    - Rate limiting (2+ sec between requests)
    - Retry with exponential backoff
    - robots.txt compliance
    - Structured output via abstract method
    """

    USER_AGENT = (
        "VisaPath-Bot/1.0 (Immigration data aggregator; "
        "contact: admin@visapath.app; respects robots.txt)"
    )

    def __init__(self) -> None:
        self._rate_limiter = RateLimiter(settings.scraper_rate_limit_delay)
        self._robots = RobotsTxtCache()
        self._playwright = None
        self._browser: Optional[Any] = None
        self._context: Optional[Any] = None

    # ------------------------------------------------------------------
    # Playwright lifecycle
    # ------------------------------------------------------------------

    async def __aenter__(self) -> "BaseScraper":
        if PLAYWRIGHT_AVAILABLE:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            self._context = await self._browser.new_context(
                user_agent=self.USER_AGENT,
                viewport={"width": 1280, "height": 800},
                locale="en-US",
            )
        return self

    async def __aexit__(self, *args: Any) -> None:
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------

    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, Exception)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        reraise=True,
    )
    async def fetch_html(self, url: str) -> str:
        """Fetch a URL respecting rate limits and robots.txt, returning HTML."""
        allowed = await self._robots.can_fetch(url, self.USER_AGENT)
        if not allowed:
            logger.warning("robots.txt disallows fetching: %s", url)
            return ""

        await self._rate_limiter.wait()

        if PLAYWRIGHT_AVAILABLE and self._context:
            page: Any = await self._context.new_page()
            try:
                await page.goto(url, wait_until="networkidle", timeout=settings.scraper_timeout * 1000)
                content = await page.content()
                return content
            finally:
                await page.close()
        else:
            async with httpx.AsyncClient(
                timeout=settings.scraper_timeout,
                headers={"User-Agent": self.USER_AGENT},
                follow_redirects=True,
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                return resp.text

    async def fetch_pdf_bytes(self, url: str) -> bytes:
        """Download a PDF file."""
        await self._rate_limiter.wait()
        async with httpx.AsyncClient(
            timeout=60,
            headers={"User-Agent": self.USER_AGENT},
            follow_redirects=True,
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp.content

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    async def scrape(self) -> list[dict[str, Any]]:
        """
        Scrape the target website and return a list of structured visa dicts.
        Each dict should contain all fields needed to populate the visa,
        requirements, and fees tables.
        """
        ...

    # ------------------------------------------------------------------
    # Utility helpers
    # ------------------------------------------------------------------

    def _safe_int(self, value: Any, default: Optional[int] = None) -> Optional[int]:
        try:
            return int(str(value).replace(",", "").strip())
        except (ValueError, TypeError):
            return default

    def _safe_float(self, value: Any, default: Optional[float] = None) -> Optional[float]:
        try:
            return float(str(value).replace(",", "").replace("$", "").replace("£", "").replace("€", "").strip())
        except (ValueError, TypeError):
            return default
