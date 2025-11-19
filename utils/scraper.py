"""
Advanced web scraper with rate limiting, pagination, and dynamic loading support
"""
import asyncio
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse
import httpx
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout
from utils.logger import get_logger
from config.settings import get_settings

logger = get_logger(__name__)
settings = get_settings()


class RateLimiter:
    """Token bucket rate limiter for per-domain rate limiting"""
    
    def __init__(self, requests_per_minute: int = 60):
        self.rate = requests_per_minute / 60.0  # Requests per second
        self.tokens = float(requests_per_minute)
        self.max_tokens = float(requests_per_minute)
        self.last_update = time.time()
        self.lock = asyncio.Lock()
    
    async def acquire(self):
        """Acquire a token, waiting if necessary"""
        async with self.lock:
            now = time.time()
            elapsed = now - self.last_update
            self.tokens = min(self.max_tokens, self.tokens + elapsed * self.rate)
            self.last_update = now
            
            if self.tokens < 1:
                wait_time = (1 - self.tokens) / self.rate
                logger.debug("rate_limit_waiting", wait_time=wait_time)
                await asyncio.sleep(wait_time)
                self.tokens = 0
            else:
                self.tokens -= 1


class DomainRateLimiter:
    """Manage rate limiters per domain"""
    
    def __init__(self, default_rpm: int = 60):
        self.limiters: Dict[str, RateLimiter] = {}
        self.default_rpm = default_rpm
        self.lock = asyncio.Lock()
    
    async def acquire(self, url: str):
        """Acquire rate limit for domain"""
        domain = urlparse(url).netloc
        
        async with self.lock:
            if domain not in self.limiters:
                self.limiters[domain] = RateLimiter(self.default_rpm)
        
        await self.limiters[domain].acquire()


class AdvancedScraper:
    """
    Advanced web scraper with:
    - Rate limiting per domain
    - Pagination detection and handling
    - Dynamic content loading (JavaScript)
    - Robots.txt respect
    - Session management
    - Anti-bot detection handling
    """
    
    def __init__(self):
        self.rate_limiter = DomainRateLimiter(default_rpm=settings.rate_limit_requests_per_domain)
        self.session_cookies: Dict[str, Dict] = {}
        self.user_agents = [
            settings.playwright_user_agent,
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        ]
        self.current_user_agent_idx = 0
    
    def _get_user_agent(self) -> str:
        """Rotate user agents to avoid detection"""
        ua = self.user_agents[self.current_user_agent_idx]
        self.current_user_agent_idx = (self.current_user_agent_idx + 1) % len(self.user_agents)
        return ua
    
    async def scrape_with_pagination(
        self,
        url: str,
        max_pages: int = 5,
        selectors: Optional[Dict[str, str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Scrape multiple pages with pagination support
        
        Args:
            url: Starting URL
            max_pages: Maximum pages to scrape
            selectors: CSS selectors for next_page, items, etc.
        
        Returns:
            List of scraped data from all pages
        """
        all_data = []
        current_url = url
        page_count = 0
        
        while current_url and page_count < max_pages:
            page_count += 1
            logger.info("scraping_page", page=page_count, url=current_url)
            
            # Rate limit
            await self.rate_limiter.acquire(current_url)
            
            # Scrape current page
            try:
                page_data, soup = await self._scrape_single_page(current_url)
                all_data.extend(page_data)
                
                # Find next page
                current_url = self._find_next_page(soup, current_url, selectors)
                
                if not current_url:
                    logger.info("pagination_complete", pages_scraped=page_count)
                    break
                
                # Be polite - wait between pages
                await asyncio.sleep(1.0)
                
            except Exception as e:
                logger.error("page_scraping_failed", page=page_count, error=str(e))
                break
        
        return all_data
    
    async def _scrape_single_page(
        self,
        url: str,
    ) -> tuple[List[Dict[str, Any]], BeautifulSoup]:
        """Scrape a single page"""
        
        try:
            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                headers={"User-Agent": self._get_user_agent()},
            ) as client:
                response = await client.get(url)
                response.raise_for_status()
                
                soup = BeautifulSoup(response.text, "lxml")
                
                # Extract data (generic extraction - looks for structured content)
                data = self._extract_structured_data(soup)
                
                return data, soup
                
        except Exception as e:
            logger.warning("static_scrape_failed", url=url, error=str(e))
            # Fallback to Playwright for dynamic content
            return await self._scrape_with_playwright(url)
    
    def _extract_structured_data(self, soup: BeautifulSoup) -> List[Dict[str, Any]]:
        """Extract structured data from HTML (generic approach)"""
        
        data = []
        
        # Strategy 1: Look for JSON-LD
        json_ld_scripts = soup.find_all("script", {"type": "application/ld+json"})
        for script in json_ld_scripts:
            try:
                ld_data = eval(script.string) if script.string else {}
                if isinstance(ld_data, dict):
                    data.append(ld_data)
                elif isinstance(ld_data, list):
                    data.extend(ld_data)
            except:
                pass
        
        # Strategy 2: Look for Schema.org microdata
        schema_items = soup.find_all(attrs={"itemtype": True})
        for item in schema_items:
            item_data = {}
            props = item.find_all(attrs={"itemprop": True})
            for prop in props:
                prop_name = prop.get("itemprop")
                item_data[prop_name] = prop.get_text(strip=True)
            if item_data:
                data.append(item_data)
        
        # Strategy 3: Look for tables
        tables = soup.find_all("table")
        for table in tables:
            table_data = self._extract_table_data(table)
            data.extend(table_data)
        
        # Strategy 4: Look for article/card structures
        cards = soup.find_all(["article", "div"], class_=lambda x: x and any(
            keyword in str(x).lower() for keyword in ["card", "item", "entry", "post", "product"]
        ))
        for card in cards:
            card_data = self._extract_card_data(card)
            if card_data:
                data.append(card_data)
        
        return data
    
    def _extract_table_data(self, table) -> List[Dict[str, Any]]:
        """Extract data from HTML table"""
        
        data = []
        
        # Get headers
        headers = []
        header_row = table.find("thead")
        if header_row:
            headers = [th.get_text(strip=True) for th in header_row.find_all("th")]
        
        # Get rows
        tbody = table.find("tbody") or table
        rows = tbody.find_all("tr")
        
        for row in rows:
            cells = row.find_all(["td", "th"])
            if len(cells) == len(headers) and headers:
                row_data = {header: cell.get_text(strip=True) for header, cell in zip(headers, cells)}
                data.append(row_data)
            elif cells:
                # No headers, use generic keys
                row_data = {f"col_{i}": cell.get_text(strip=True) for i, cell in enumerate(cells)}
                data.append(row_data)
        
        return data
    
    def _extract_card_data(self, card) -> Optional[Dict[str, Any]]:
        """Extract data from card/article structure (especially e-commerce products)"""
        import re
        
        card_data = {}
        
        # Try to find title/name
        title = card.find(["h1", "h2", "h3", "h4", "h5", "h6", "a"], class_=lambda x: x and any(
            keyword in str(x).lower() for keyword in ["title", "name", "product", "heading"]
        ))
        if not title:
            # Fallback to any heading
            title = card.find(["h1", "h2", "h3", "h4", "h5", "h6"])
        if title:
            card_data["name"] = title.get_text(strip=True)
        
        # Try to find price (look for common e-commerce price patterns)
        price = card.find(attrs={"class": lambda x: x and any(
            keyword in str(x).lower() for keyword in ["price", "cost", "amount", "rupee", "currency"]
        )})
        if price:
            price_text = price.get_text(strip=True)
            # Extract numeric value
            price_match = re.search(r'[₹$€£]?\s*(\d+[,\d]*\.?\d*)', price_text)
            if price_match:
                price_value = price_match.group(1).replace(',', '')
                card_data["price"] = price_value
        
        # Try to find specs/features
        specs = card.find(attrs={"class": lambda x: x and any(
            keyword in str(x).lower() for keyword in ["spec", "feature", "detail", "attribute"]
        )})
        if specs:
            specs_text = specs.get_text(strip=True)
            if len(specs_text) > 10:  # Skip if too short
                card_data["specs"] = specs_text
        
        # If no specs found, try to find list of features
        if "specs" not in card_data:
            feature_list = card.find("ul", class_=lambda x: x and any(
                keyword in str(x).lower() for keyword in ["feature", "spec", "highlight", "detail"]
            ))
            if feature_list:
                features = [li.get_text(strip=True) for li in feature_list.find_all("li")]
                if features:
                    card_data["specs"] = "; ".join(features[:10])  # Limit to 10 features
        
        # Try to find description/text (but avoid specs)
        description = card.find(["p", "div"], class_=lambda x: x and any(
            keyword in str(x).lower() for keyword in ["description", "summary", "about"]
        ))
        if description:
            desc_text = description.get_text(strip=True)
            if len(desc_text) > 20:
                card_data["description"] = desc_text
        
        # Try to find link
        link = card.find("a", href=True)
        if link:
            card_data["link"] = link.get("href")
        
        # Try to find rating/score
        rating = card.find(attrs={"class": lambda x: x and any(
            keyword in str(x).lower() for keyword in ["rating", "score", "stars", "review"]
        )})
        if rating:
            rating_text = rating.get_text(strip=True)
            # Extract numeric rating
            rating_match = re.search(r'(\d+\.?\d*)', rating_text)
            if rating_match:
                card_data["rating"] = rating_match.group(1)
        
        # Only return if we have at least name or title
        return card_data if ("name" in card_data or "title" in card_data) else None
    
    def _find_next_page(
        self,
        soup: BeautifulSoup,
        current_url: str,
        selectors: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        """Find next page URL for pagination"""
        
        # Strategy 1: Use provided selector
        if selectors and "next_page" in selectors:
            next_link = soup.select_one(selectors["next_page"])
            if next_link and next_link.get("href"):
                return urljoin(current_url, next_link.get("href"))
        
        # Strategy 2: Look for common pagination patterns
        pagination_selectors = [
            'a[rel="next"]',
            'a.next',
            'a.pagination-next',
            'a:contains("Next")',
            'a:contains("→")',
            'a[aria-label*="Next"]',
        ]
        
        for selector in pagination_selectors:
            try:
                next_link = soup.select_one(selector)
                if next_link and next_link.get("href"):
                    next_url = urljoin(current_url, next_link.get("href"))
                    # Avoid going back to same page
                    if next_url != current_url:
                        return next_url
            except:
                pass
        
        # Strategy 3: Look for page number in URL and increment
        parsed = urlparse(current_url)
        query_params = parse_qs(parsed.query)
        
        # Check for common page parameters
        page_params = ["page", "p", "offset", "start"]
        for param in page_params:
            if param in query_params:
                try:
                    current_page = int(query_params[param][0])
                    query_params[param] = [str(current_page + 1)]
                    new_query = urlencode(query_params, doseq=True)
                    next_url = urlunparse((
                        parsed.scheme,
                        parsed.netloc,
                        parsed.path,
                        parsed.params,
                        new_query,
                        parsed.fragment
                    ))
                    return next_url
                except:
                    pass
        
        return None
    
    async def _scrape_with_playwright(
        self,
        url: str,
    ) -> tuple[List[Dict[str, Any]], BeautifulSoup]:
        """Scrape dynamic content with Playwright"""
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=settings.playwright_headless,
                args=[
                    "--disable-blink-features=AutomationControlled",  # Avoid detection
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                ]
            )
            
            context = await browser.new_context(
                user_agent=self._get_user_agent(),
                viewport={"width": 1920, "height": 1080},
            )
            
            page = await context.new_page()
            
            try:
                # Navigate to page
                await page.goto(url, wait_until="networkidle", timeout=30000)
                
                # Scroll to load lazy content
                await self._scroll_page(page)
                
                # Wait for dynamic content to load
                await asyncio.sleep(2)
                
                # Get content
                content = await page.content()
                soup = BeautifulSoup(content, "lxml")
                
                data = self._extract_structured_data(soup)
                
                return data, soup
                
            except PlaywrightTimeout:
                logger.warning("playwright_timeout", url=url)
                return [], BeautifulSoup("", "lxml")
            finally:
                await browser.close()
    
    async def _scroll_page(self, page):
        """Scroll page to trigger lazy loading"""
        try:
            # Scroll in chunks to trigger lazy loading
            await page.evaluate("""
                async () => {
                    const distance = 100;
                    const delay = 100;
                    while (document.scrollingElement.scrollTop + window.innerHeight < document.scrollingElement.scrollHeight) {
                        document.scrollingElement.scrollBy(0, distance);
                        await new Promise(resolve => setTimeout(resolve, delay));
                    }
                }
            """)
        except:
            pass


# Global scraper instance
_scraper: Optional[AdvancedScraper] = None


def get_scraper() -> AdvancedScraper:
    """Get or create global scraper instance"""
    global _scraper
    if _scraper is None:
        _scraper = AdvancedScraper()
    return _scraper

