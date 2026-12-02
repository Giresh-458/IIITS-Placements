import asyncio
import uuid
from typing import Dict, Any, List, Tuple
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from urllib.parse import parse_qs, urlparse, urljoin

from crawlee.crawlers import BeautifulSoupCrawler, BeautifulSoupCrawlingContext
from crawlee.router import Router
from crawlee import Request
from playwright.async_api import async_playwright

from src.extraction.event_extractor import extract_candidates_from_pages
from src.dedup.event_dedup import deduplicate_events, normalize_url
from src.telemetry.crawl_metrics import CrawlTelemetry

class CrawlerEngine:
    def __init__(self, seeds: List[Dict], max_pages: int = 15, max_depth: int = 2):
        self.seeds = seeds
        self.telemetry = CrawlTelemetry(run_id=str(uuid.uuid4()))
        self.discovered_events = []
        self.crawled_pages: List[Dict[str, Any]] = []
        self.global_max_pages = max_pages
        self.global_max_depth = max_depth
        # Reserve URLs when they are queued to make per-source budgets reliable.
        self._scheduled_urls_by_source: Dict[str, set] = {}
        # Track logical URLs outside Request.user_data because Crawlee may copy it on retry.
        self._recorded_logical_requests: set[str] = set()
        self._recorded_http_requests: set[str] = set()
        self._recorded_successful_pages: set[str] = set()
        self.router = Router[BeautifulSoupCrawlingContext]()
        self.setup_router()

    @staticmethod
    def _request_identity(request: Any) -> str:
        return str(
            getattr(request, "id", None)
            or getattr(request, "unique_key", None)
            or request.url
        )

    def _record_logical_page_attempt(self, request: Any, institution: str) -> None:
        """Count a queued URL once, even if Crawlee retries it."""
        request_identity = self._request_identity(request)
        if request_identity in self._recorded_logical_requests:
            return

        self._recorded_logical_requests.add(request_identity)
        self._source_stats(institution)["pages_visited"] += 1
        self.telemetry.pages_attempted += 1
        self.telemetry.requests_attempted += 1

    def _record_http_request(self, request: Any) -> None:
        """Count each distinct crawled URL once, not every retry attempt."""
        request_identity = self._request_identity(request)
        if request_identity not in self._recorded_http_requests:
            self._recorded_http_requests.add(request_identity)
            self.telemetry.http_requests += 1

    def _source_stats(self, institution: str) -> Dict[str, Any]:
        return self.telemetry.source_stats.setdefault(
            institution,
            {
                "pages_visited": 0,
                "pages_succeeded": 0,
                "pages_failed": 0,
                "events_found": 0,
                "browser_escalations": 0,
                "stop_reason": None,
            },
        )

    def _record_page_success(self, request: Any, institution: str) -> None:
        """Count a successful URL once, even when its handler is retried."""
        request_identity = self._request_identity(request)
        if request_identity in self._recorded_successful_pages:
            return

        self._recorded_successful_pages.add(request_identity)
        stats = self._source_stats(institution)
        stats["pages_succeeded"] += 1
        self.telemetry.pages_succeeded += 1
        self.telemetry.requests_succeeded += 1

    def _record_failed_request(self, url: str, institution: str, error: Exception) -> None:
        stats = self._source_stats(institution)
        message = str(error)
        lowered = message.lower()
        if "403" in lowered or "forbidden" in lowered or "session is blocked" in lowered:
            reason = "BLOCKED_OR_FORBIDDEN"
        elif "404" in lowered or "not found" in lowered:
            reason = "HTTP_404"
        else:
            reason = "REQUEST_FAILED"

        stats["pages_failed"] += 1
        self.telemetry.pages_failed += 1
        self.telemetry.requests_failed += 1
        if stats["pages_succeeded"] == 0:
            stats["stop_reason"] = reason
        elif stats.get("stop_reason") is None:
            stats["stop_reason"] = "PARTIAL_REQUEST_FAILURES"

        self.telemetry.exceptions.append(
            {
                "url": url,
                "institution": institution,
                "stop_reason": reason,
                "error": message,
            }
        )

    def _select_child_urls(
        self,
        links: List[Any],
        page_url: str,
        seed_url: str,
        scheduled_urls: set,
        remaining_slots: int,
    ) -> List[str]:
        """Select relevant same-host links without enqueueing auth/logout endpoints."""
        if remaining_slots <= 0:
            return []

        base_domain = urlparse(seed_url).netloc
        keywords = ("notice", "drive", "hiring", "career", "event", "page", "archive", "circular")
        blocked_segments = {"login", "logout", "log-in", "log-out", "signin", "sign-in", "admin"}
        selected = []

        parsed_links = []
        for link in links:
            if isinstance(link, tuple):
                if len(link) >= 3:
                    href, anchor_text, in_content = link[0], link[1], bool(link[2])
                else:
                    href, anchor_text = link[0], link[1]
                    in_content = False
            else:
                href, anchor_text, in_content = link, "", False
            parsed_links.append((in_content, href, anchor_text))

        # Follow links inside article/main content before navigation links.
        for _, href, anchor_text in sorted(parsed_links, key=lambda item: not item[0]):
            full_url = normalize_url(urljoin(page_url, href))
            parsed = urlparse(full_url)
            if parsed.netloc != base_domain or full_url in scheduled_urls:
                continue

            path_segments = [segment.lower() for segment in parsed.path.split("/") if segment]
            if any(
                segment in blocked_segments
                or segment.startswith("wp-login")
                or segment.startswith("wp-admin")
                for segment in path_segments
            ):
                continue
            query = parse_qs(parsed.query)
            if any(
                key.lower() == "action"
                and any(value.lower() in {"logout", "log_out", "signout"} for value in values)
                for key, values in query.items()
            ):
                continue

            searchable = f"{href} {anchor_text}".lower()
            if not any(keyword in searchable for keyword in keywords):
                continue

            scheduled_urls.add(full_url)
            selected.append(full_url)
            if len(selected) >= remaining_slots:
                break

        return selected

    def _is_login_wall(self, soup, text: str) -> bool:
        """Detect a short page that is only an authentication form."""
        if len(text) > 1500:
            return False
        lowered = text.lower()
        if not any(term in lowered for term in ("log in", "login", "sign in", "password")):
            return False
        return soup.find("input", {"type": "password"}) is not None

    def setup_router(self):
        @self.router.default_handler
        async def default_handler(context: BeautifulSoupCrawlingContext):
            url = context.request.url
            depth = context.request.user_data.get('depth', 0)
            seed_url = context.request.user_data.get('seed_url', url)
            inst = context.request.user_data.get('institution', 'UNKNOWN')
            self._record_logical_page_attempt(context.request, inst)
            self._record_http_request(context.request)
            stats = self._source_stats(inst)

            source_max_pages = context.request.user_data.get('max_pages', 15)
            source_max_depth = context.request.user_data.get('max_depth', 2)
            if stats['pages_visited'] > source_max_pages:
                stats['stop_reason'] = "BUDGET_EXHAUSTED"
                return

            response = getattr(context, 'http_response', None)
            status_code = getattr(response, 'status_code', None)
            if status_code == 403:
                self.telemetry.forbidden_blocks += 1
                self.telemetry.pages_failed += 1
                self.telemetry.requests_failed += 1
                stats['pages_failed'] += 1
                stats['stop_reason'] = "BLOCKED_OR_FORBIDDEN"
                return
            if status_code is not None and status_code >= 400:
                self.telemetry.pages_failed += 1
                self.telemetry.requests_failed += 1
                stats['pages_failed'] += 1
                stats['stop_reason'] = f"HTTP_{status_code}"
                return

            if "login" in url.lower():
                self.telemetry.authentication_blocks += 1
                self.telemetry.pages_failed += 1
                self.telemetry.requests_failed += 1
                stats['pages_failed'] += 1
                stats['stop_reason'] = "AUTHENTICATION_REQUIRED"
                return

            html = str(context.soup)
            text = context.soup.get_text(separator="\n", strip=True)

            # A login form served at a non-login URL is still an auth wall.
            if self._is_login_wall(context.soup, text):
                self.telemetry.authentication_blocks += 1
                self.telemetry.pages_failed += 1
                self.telemetry.requests_failed += 1
                stats['pages_failed'] += 1
                stats['stop_reason'] = "AUTHENTICATION_REQUIRED"
                return

            self._record_page_success(context.request, inst)

            # If browser escalation fails, keep extracting from the static HTTP
            # response rather than silently discarding potentially useful evidence.
            if len(text) < 2000 and "loading" in html.lower():
                self.telemetry.browser_escalations += 1
                stats['browser_escalations'] += 1
                html, text = await self.fetch_with_playwright(
                    url, fallback_html=html, fallback_text=text
                )

            # Stage 2 owns fetching and capture only. Parsing belongs to Stage 3.
            self.crawled_pages.append(
                {
                    "url": url,
                    "seed_url": seed_url,
                    "institution": inst,
                    "html": html,
                    "text": text,
                    "depth": depth,
                    "http_status": status_code,
                }
            )

            if depth < source_max_depth:
                scheduled_urls = self._scheduled_urls_by_source.setdefault(inst, set())
                remaining_slots = source_max_pages - len(scheduled_urls)
                links = [
                    (
                        anchor['href'],
                        anchor.get_text(" ", strip=True),
                        anchor.find_parent(["article", "main"]) is not None,
                    )
                    for anchor in context.soup.find_all('a', href=True)
                ]
                urls_to_enqueue = self._select_child_urls(
                    links, url, seed_url, scheduled_urls, remaining_slots
                )
                if urls_to_enqueue:
                    requests = [
                        Request.from_url(
                            url=child_url,
                            user_data={
                                'depth': depth + 1,
                                'seed_url': seed_url,
                                'institution': inst,
                                'max_pages': source_max_pages,
                                'max_depth': source_max_depth,
                            },
                        )
                        for child_url in urls_to_enqueue
                    ]
                    await context.add_requests(requests)

    async def fetch_with_playwright(
        self,
        url: str,
        fallback_html: str = "",
        fallback_text: str = "",
    ) -> Tuple[str, str]:
        self.telemetry.browser_pages += 1
        try:
            async with async_playwright() as p:
                browser = None
                try:
                    browser = await p.chromium.launch()
                    page = await browser.new_page()
                    await page.goto(url, wait_until="networkidle", timeout=15000)
                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")
                    text = soup.get_text(separator="\n", strip=True)
                    return html, text
                finally:
                    if browser is not None:
                        try:
                            await browser.close()
                        except Exception:
                            # Cleanup failure must not mask already retrieved content.
                            pass
        except Exception:
            self.telemetry.browser_failures += 1
            return fallback_html, fallback_text

    async def crawl_pages(self):
        self.crawled_pages = []
        self.telemetry.started_at = datetime.utcnow()
        crawler = BeautifulSoupCrawler(
            request_handler=self.router,
            max_request_retries=2,
            request_handler_timeout=timedelta(seconds=20)
        )

        @crawler.error_handler
        async def record_retry(context, error):
            request = context.request
            institution = request.user_data.get("institution", "UNKNOWN")
            self.telemetry.retries += 1
            self._record_logical_page_attempt(request, institution)
            return None

        @crawler.failed_request_handler
        async def record_terminal_failure(context, error):
            request = context.request
            institution = request.user_data.get("institution", "UNKNOWN")
            self._record_logical_page_attempt(request, institution)
            self._record_http_request(request)
            self._record_failed_request(request.url, institution, error)

        requests = []
        supported_categories = {
            "P0_DIRECT_EVENT_FEED",
            "P0_PUBLIC_EVENT_ARCHIVE",
            "P0_EVENT_INDEX_WITH_CHILD_DETAILS",
        }
        self._scheduled_urls_by_source = {}
        self._recorded_logical_requests = set()
        self._recorded_http_requests = set()
        self._recorded_successful_pages = set()
        for source in self.seeds:
            if source.get("source_category") not in supported_categories:
                continue

            self.telemetry.sources_attempted += 1
            institution = source["institution"]
            seed_url = normalize_url(source["seed_url"])
            stats = self._source_stats(institution)
            limits = source.get('crawl_limits', {})
            max_pages = limits.get('max_pages', self.global_max_pages)
            max_depth = limits.get('max_depth', self.global_max_depth)
            scheduled_urls = self._scheduled_urls_by_source.setdefault(
                f"{institution}|{seed_url}", set()
            )
            if seed_url in scheduled_urls:
                continue
            if len(scheduled_urls) >= max_pages:
                stats["stop_reason"] = "BUDGET_EXHAUSTED"
                continue
            scheduled_urls.add(seed_url)

            requests.append(
                Request.from_url(
                    url=seed_url,
                    user_data={
                        'depth': 0,
                        'seed_url': source['seed_url'],
                        'institution': institution,
                        'max_pages': max_pages,
                        'max_depth': max_depth,
                    },
                )
            )

        await crawler.run(requests)

        for stats in self.telemetry.source_stats.values():
            if stats.get("pages_succeeded", 0) == 0 and not stats.get("stop_reason"):
                stats["stop_reason"] = "NO_SUCCESSFUL_PAGE"

        self.telemetry.sources_succeeded = sum(
            1 for stats in self.telemetry.source_stats.values()
            if stats.get("pages_succeeded", 0) > 0
        )
        self.telemetry.sources_failed = max(
            0, self.telemetry.sources_attempted - self.telemetry.sources_succeeded
        )
        self.telemetry.finished_at = datetime.utcnow()
        self.telemetry.duration_seconds = (
            self.telemetry.finished_at - self.telemetry.started_at
        ).total_seconds()

        # Stage 2 returns successful raw page captures; Stage 3 extracts events.
        return self.crawled_pages, self.telemetry


    async def run(self):
        """Backward-compatible crawl-and-extract API for legacy callers."""
        pages, telemetry = await self.crawl_pages()
        candidates = extract_candidates_from_pages(pages)
        self.discovered_events = candidates
        for candidate in candidates:
            telemetry.event_candidates_found += 1
            stats = self._source_stats(candidate.institution)
            stats["events_found"] += 1

        self.discovered_events = deduplicate_events(self.discovered_events)
        telemetry.events_deduplicated = len(self.discovered_events)
        telemetry.finished_at = datetime.utcnow()
        telemetry.duration_seconds = (
            telemetry.finished_at - telemetry.started_at
        ).total_seconds()
        return self.discovered_events, telemetry
