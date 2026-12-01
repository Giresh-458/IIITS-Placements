"""Recent off-campus drive collection from public, dated RSS feeds.

Sources:
- FreshersNow (WordPress RSS, category "Off Campus")
- OffCampusJobs4U (WordPress RSS, "Off Campus" categories)

Only fields present in the feed or detail page are used. Missing branches,
CTC, or deadlines stay empty. Closed and older drives are skipped.
"""

from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from dateutil import parser as date_parser
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.config.settings import settings
from src.models.domain import HiringEventCandidate
from src.normalization.branch_normalizer import normalize_branch
from src.normalization.compensation_normalizer import normalize_compensation
from src.normalization.date_normalizer import parse_date_to_iso

_DEFAULT_SOURCES_FILE = (
    Path(__file__).resolve().parents[2] / "config" / "offcampus_sources.json"
)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
    )
}

_TECH_ROLE = re.compile(
    r"software|developer|engineer|programmer|sde|data|analyst|analytics|"
    r"cloud|devops|cyber|security|artificial intelligence|\bai\b|\bml\b|"
    r"machine learning|\bqa\b|test|technology|\bit\b|architect|scientist",
    re.IGNORECASE,
)

_NON_TECH_ROLE = re.compile(
    r"\b(?:civil|mechanical|structural|structures?|chemical|finance|accounting|"
    r"operations|human resources|hr|sales|marketing|procurement|grants?)\b",
    re.IGNORECASE,
)

_GENERIC_DEGREE = re.compile(
    r"any graduate|any degree|any branch|b\.?e\.?\s*/?\s*b\.?tech|"
    r"b\.?tech|engineering|bachelor|master|graduate",
    re.IGNORECASE,
)

_NON_TECH_FIELD = re.compile(
    r"\b(?:business administration|commerce|accounting|finance|"
    r"chemistry|biology|pharmacy|management|arts|sports management)\b",
    re.IGNORECASE,
)

_CLOSED = re.compile(
    r"applications?\s+closed|application\s+closed|job\s+closed|"
    r"position\s+closed|no longer accepting|expired",
    re.IGNORECASE,
)

_DATE_TEXT = re.compile(
    r"(?:last date(?: to (?:apply|register))?|apply before|deadline)\s*[:\-]?\s*"
    r"([A-Za-z]{3,9}\s+\d{1,2},?\s+20\d{2}|\d{1,2}\s+[A-Za-z]{3,9},?\s+20\d{2}|"
    r"\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|20\d{2}-\d{2}-\d{2})",
    re.IGNORECASE,
)

_FIELD_ALIASES = {
    "company": ("name of the company", "company", "hiring organization"),
    "role": ("job role", "job role / designation", "designation", "role"),
    "qualification": (
        "educational qualification",
        "educational qualifications",
        "qualification",
        "qualifications",
        "academic qualification",
        "eligibility criteria",
    ),
    "branches": (
        "eligible engineering branches",
        "eligible branches",
        "engineering branches",
        "branch",
        "branches",
    ),
    "ctc": ("salary / ctc", "salary / ctc package", "salary", "ctc", "package"),
    "location": ("job location", "location"),
    "last_date": ("last date", "last date to register", "last date to apply"),
    "batch": ("eligible batches", "year of passing", "batch"),
}


def _clean(value: Optional[str]) -> str:
    return " ".join(str(value or "").split()).strip()


def _table_fields(soup: BeautifulSoup) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = [
                _clean(cell.get_text(" ", strip=True))
                for cell in row.find_all(["th", "td"])
            ]
            if len(cells) < 2 or not cells[0]:
                continue
            key = cells[0].lower().rstrip(":")
            fields.setdefault(key, " | ".join(cell for cell in cells[1:] if cell))
    return fields


def _first_field(fields: Dict[str, str], aliases: Tuple[str, ...]) -> Optional[str]:
    for alias in aliases:
        if fields.get(alias):
            return fields[alias]
    return None


def load_source_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load the source list from JSON so adding a feed is config-only."""
    configured = os.environ.get("OFFCAMPUS_SOURCES_FILE")
    source_path = Path(configured) if configured else (path or _DEFAULT_SOURCES_FILE)
    data = json.loads(source_path.read_text(encoding="utf-8"))
    sources = data.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("off-campus source config must contain a non-empty sources list")
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise ValueError(f"source {index} must be an object")
        if source.get("type") not in {"rss", "html_listing"}:
            raise ValueError(f"source {index} has unsupported type {source.get('type')!r}")
        urls = source.get("urls")
        if not isinstance(urls, list) or not urls:
            raise ValueError(f"source {index} must contain urls")
        for url in urls:
            parsed = urlparse(str(url))
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ValueError(f"source {index} has invalid URL {url!r}")
    return data


def _default_fetcher() -> Callable[[str], requests.Response]:
    session = requests.Session()
    retry = Retry(
        total=2,
        connect=2,
        read=2,
        status=2,
        backoff_factor=0.6,
        allowed_methods=frozenset({"GET"}),
        status_forcelist=(429, 500, 502, 503, 504, 520, 521, 522, 523, 524, 525),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(_HEADERS)
    return lambda url: session.get(url, timeout=25)


def parse_listing_links(
    html: str,
    listing_url: str,
    source_name: str,
    exclude_url_parts: Optional[List[str]] = None,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Extract candidate detail links from a public HTML archive page."""
    soup = BeautifulSoup(html, "html.parser")
    host = urlparse(listing_url).netloc
    exclude = exclude_url_parts or []
    items: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = urljoin(listing_url, anchor["href"])
        parsed = urlparse(href)
        if parsed.scheme not in {"http", "https"} or parsed.netloc != host:
            continue
        if href.rstrip("/") == listing_url.rstrip("/"):
            continue
        if any(part.lower() in href.lower() for part in exclude):
            continue
        title = _clean(anchor.get_text(" ", strip=True))
        if len(title) < 20:
            continue
        if href in seen:
            continue
        seen.add(href)
        items.append(
            {
                "title": title,
                "url": href,
                "published_at": None,
                "categories": [],
                "source": source_name,
                "feed_url": listing_url,
            }
        )
        if limit is not None and len(items) >= limit:
            break
    return items


def _published_from_html(html: str) -> Optional[datetime]:
    soup = BeautifulSoup(html, "html.parser")
    for meta in soup.find_all("meta"):
        key = meta.get("property") or meta.get("name")
        if key in {"article:published_time", "datePublished"} and meta.get("content"):
            try:
                value = date_parser.parse(meta["content"])
                return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError, OverflowError):
                continue
    for node in soup.find_all("time"):
        value = node.get("datetime")
        if value:
            try:
                parsed = date_parser.parse(value)
                return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError, OverflowError):
                continue
    return None


def _company_from_title(title: str) -> Optional[str]:
    value = _clean(title)
    value = re.sub(r"\s*\|\s*.*$", "", value)
    match = re.match(
        r"(.+?)\s+(?:off[\s-]?campus|offcampus|recruitment|walk[\s-]?in|hiring)\b",
        value,
        re.IGNORECASE,
    )
    if match:
        company = _clean(match.group(1))
        if company:
            return company
    return None


def _role_from_title(title: str) -> Optional[str]:
    for separator in (" – ", " — ", " | ", " - "):
        if separator in title:
            role = _clean(title.rsplit(separator, 1)[-1])
            if role:
                return role
    return None


def _branch_codes(qualification: str, explicit: str, role: str) -> List[str]:
    branch_text = explicit or qualification
    codes: List[str] = []
    for chunk in re.split(r"[,;/|]|\band\b|&", branch_text or ""):
        for code in normalize_branch([chunk]):
            if code not in codes:
                codes.append(code)
    if codes:
        return codes
    if (
        _TECH_ROLE.search(role or "")
        and _GENERIC_DEGREE.search(qualification or "")
        and not _NON_TECH_FIELD.search(qualification or "")
    ):
        return ["ALL_BRANCHES"]
    return []


def _batch(raw: str, title: str) -> Tuple[Optional[str], Optional[int]]:
    text = _clean(raw or title)
    years = re.findall(r"\b(202[4-9])\b", text)
    if not years:
        return None, None
    selected = [year for year in years if year in {"2026", "2027", "2028"}]
    if not selected:
        return None, None
    year = int(selected[0])
    return f"{', '.join(dict.fromkeys(selected))} Batch", year


def _ctc(raw: str) -> Tuple[Optional[float], Optional[str]]:
    value = _clean(raw)
    if not value:
        return None, None
    if re.search(
        r"not disclosed|not specified|as per industry|best in industry|"
        r"no fixed|ongoing|asap",
        value,
        re.IGNORECASE,
    ):
        return None, value
    amount, _, unit, _, _ = normalize_compensation(value, value)
    if unit == "LPA" and amount is not None:
        return float(amount), value
    return None, value


def parse_detail(
    html: str,
    url: str,
    source_name: str,
    feed_url: str,
    title: str,
    published_at: datetime,
    today: Optional[date] = None,
) -> Optional[HiringEventCandidate]:
    """Parse one public detail page. Return None when closed or undated."""
    today = today or datetime.now(timezone.utc).date()
    soup = BeautifulSoup(html, "html.parser")
    page_text = _clean(soup.get_text(" ", strip=True))
    if _CLOSED.search(page_text[:5000]) or _CLOSED.search(title):
        return None

    fields = _table_fields(soup)
    company = _first_field(fields, _FIELD_ALIASES["company"]) or _company_from_title(title)
    if not company:
        return None
    role = _first_field(fields, _FIELD_ALIASES["role"]) or _role_from_title(title)
    if not role or not _TECH_ROLE.search(role) or (
        _NON_TECH_ROLE.search(role) and not re.search(r"software|developer|data|cyber|cloud|\bit\b", role, re.IGNORECASE)
    ):
        return None

    qualification = _first_field(fields, _FIELD_ALIASES["qualification"]) or ""
    explicit_branches = _first_field(fields, _FIELD_ALIASES["branches"]) or ""
    branches = _branch_codes(qualification, explicit_branches, role)

    last_text = _first_field(fields, _FIELD_ALIASES["last_date"]) or ""
    match = _DATE_TEXT.search(page_text)
    if match and not last_text:
        last_text = match.group(1)
    last_date = None
    if last_text:
        last_date = parse_date_to_iso(last_text, page_text)
        if not last_date:
            try:
                last_date = date_parser.parse(last_text, fuzzy=True).date().isoformat()
            except (ValueError, OverflowError, TypeError):
                last_date = None
    if last_text and re.search(r"closed|expired", last_text, re.IGNORECASE):
        return None
    if last_date:
        try:
            if date.fromisoformat(last_date) < today:
                return None
        except ValueError:
            pass

    ctc_amount, ctc_raw = _ctc(_first_field(fields, _FIELD_ALIASES["ctc"]) or "")
    batch_raw, graduation_year = _batch(
        _first_field(fields, _FIELD_ALIASES["batch"]) or "", title
    )
    location = _first_field(fields, _FIELD_ALIASES["location"])
    published_date = published_at.astimezone(timezone.utc).date()

    evidence_text = " ".join(
        part
        for part in (
            _clean(explicit_branches or qualification),
            _clean(last_text),
            _clean(ctc_raw),
        )
        if part
    )[:600]

    evidence = {
        "company": {
            "text": _clean(_first_field(fields, _FIELD_ALIASES["company"]) or title),
            "method": "offcampus_table_or_title",
            "confidence": "HIGH",
        },
        "role": {
            "text": _clean(_first_field(fields, _FIELD_ALIASES["role"]) or title),
            "method": "offcampus_table_or_title",
            "confidence": "HIGH",
        },
        "branch": {
            "text": evidence_text or "No branch qualification stated",
            "method": "offcampus_qualification_table",
            "confidence": "MEDIUM" if branches else "UNKNOWN",
        },
        "event_date": {
            "text": published_at.isoformat(),
            "method": "offcampus_rss_pubdate",
            "confidence": "HIGH",
        },
    }
    if last_date:
        evidence["registration_deadline"] = {
            "text": _clean(last_text),
            "method": "offcampus_deadline_field",
            "confidence": "HIGH",
        }
    if ctc_raw:
        evidence["ctc"] = {
            "text": ctc_raw,
            "method": "offcampus_salary_field",
            "confidence": "HIGH" if ctc_amount is not None else "MEDIUM",
        }
    if batch_raw:
        evidence["batch"] = {
            "text": batch_raw,
            "method": "offcampus_batch_field",
            "confidence": "HIGH",
        }

    return HiringEventCandidate(
        institution=f"{source_name} (Off-campus)",
        company_name=company,
        event_title=title,
        event_url=url,
        source_seed_url=feed_url,
        role=role,
        eligible_branches=branches,
        batch=batch_raw,
        graduation_year=graduation_year,
        ctc=ctc_amount,
        ctc_raw=ctc_raw,
        event_date=datetime.combine(published_date, time.min),
        event_date_raw=published_date.isoformat(),
        registration_deadline=(
            datetime.combine(date.fromisoformat(last_date), time.min)
            if last_date
            else None
        ),
        registration_deadline_raw=last_text or None,
        campus_mode="Off Campus",
        event_status="ACTIVE_OPPORTUNITY",
        raw_text_excerpt=evidence_text or page_text[:600],
        evidence=evidence,
        source_metadata={
            "feed": feed_url,
            "source": source_name,
            "published_at": published_at.isoformat(),
            "last_date_raw": last_text or None,
            "qualification_raw": qualification or None,
            "location": location,
        },
    )


def parse_feed(
    xml_bytes: bytes,
    source_name: str,
    feed_url: str,
    now: Optional[datetime] = None,
    recent_days: Optional[int] = None,
) -> List[Dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    recent_days = (
        recent_days
        if recent_days is not None
        else settings.offcampus_recent_days
    )
    cutoff = now - timedelta(days=recent_days)
    root = ET.fromstring(xml_bytes)
    items: List[Dict[str, Any]] = []
    for item in root.findall("./channel/item"):
        title = _clean(item.findtext("title"))
        link = _clean(item.findtext("link"))
        pub_raw = _clean(item.findtext("pubDate"))
        categories = [_clean(cat.text) for cat in item.findall("category") if cat.text]
        haystack = f"{title} {' '.join(categories)}".lower()
        if not link or not pub_raw:
            continue
        if not (
            "off campus" in haystack
            or "off-campus" in haystack
            or "offcampus" in haystack
        ):
            continue
        if "walkin" in haystack or "walk-in" in haystack or "internship" in haystack:
            continue
        if not any(year in haystack for year in ("2026", "2027", "2028")):
            continue
        try:
            published = parsedate_to_datetime(pub_raw)
        except (TypeError, ValueError, OverflowError):
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        if published < cutoff or published > now + timedelta(days=1):
            continue
        items.append(
            {
                "title": title,
                "url": link,
                "published_at": published,
                "categories": categories,
                "source": source_name,
                "feed_url": feed_url,
            }
        )
    return items


def collect_offcampus_candidates(
    now: Optional[datetime] = None,
    recent_days: Optional[int] = None,
    fetcher: Optional[Callable[[str], requests.Response]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Tuple[List[HiringEventCandidate], Dict[str, Any]]:
    """Fetch configured public sources and return recent, non-closed candidates."""
    now = now or datetime.now(timezone.utc)
    config = config or load_source_config()
    recent_days = (
        recent_days
        if recent_days is not None
        else int(config.get("recent_days") or settings.offcampus_recent_days)
    )
    cutoff = now - timedelta(days=recent_days)
    fetcher = fetcher or _default_fetcher()
    sources = [source for source in config["sources"] if source.get("enabled", True)]
    telemetry: Dict[str, Any] = {
        "feeds_attempted": sum(len(source["urls"]) for source in sources),
        "feeds_succeeded": 0,
        "items_seen": 0,
        "items_selected": 0,
        "details_fetched": 0,
        "candidates": 0,
        "skipped_closed": 0,
        "skipped_old": 0,
        "skipped_undated": 0,
        "errors": [],
    }
    pending: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()

    for source in sources:
        source_name = str(source["name"])
        for source_url in source["urls"]:
            try:
                response = fetcher(source_url)
                response.raise_for_status()
                if source["type"] == "rss":
                    items = parse_feed(
                        response.content,
                        source_name,
                        source_url,
                        now=now,
                        recent_days=recent_days,
                    )
                else:
                    items = parse_listing_links(
                        response.text,
                        source_url,
                        source_name,
                        source.get("exclude_url_parts") or [],
                        limit=source.get("max_items"),
                    )
                telemetry["feeds_succeeded"] += 1
                telemetry["items_seen"] += len(items)
                for item in items:
                    if item["url"] not in seen_urls:
                        seen_urls.add(item["url"])
                        pending.append(item)
            except Exception as exc:  # noqa: BLE001 - one source is non-fatal
                telemetry["errors"].append(f"{source_name} {source_url}: {exc}")

    candidates: List[HiringEventCandidate] = []
    for item in pending:
        telemetry["items_selected"] += 1
        try:
            detail = fetcher(item["url"])
            detail.raise_for_status()
            telemetry["details_fetched"] += 1
            published = item.get("published_at") or _published_from_html(detail.text)
            if published is None:
                telemetry["skipped_undated"] += 1
                continue
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
            if published < cutoff or published > now + timedelta(days=1):
                telemetry["skipped_old"] += 1
                continue
            candidate = parse_detail(
                detail.text,
                item["url"],
                item["source"],
                item["feed_url"],
                item["title"],
                published,
                today=now.date(),
            )
            if candidate is None:
                telemetry["skipped_closed"] += 1
                continue
            candidates.append(candidate)
        except Exception as exc:  # noqa: BLE001 - one detail is non-fatal
            telemetry["errors"].append(f"{item['url']}: {exc}")

    telemetry["candidates"] = len(candidates)
    return candidates, telemetry
