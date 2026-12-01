from datetime import date, datetime, timezone

from src.collectors.offcampus import (
    collect_offcampus_candidates,
    load_source_config,
    parse_detail,
    parse_feed,
)

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)


def _detail_html(role="Software Engineer", qualification="Bachelor's degree", last_date="31 December 2026"):
    return f"""
    <html><head>
      <meta property="article:published_time" content="2026-11-24T10:00:00+00:00">
    </head><body>
    <h1>Acme Off Campus Drive</h1>
    <table>
      <tr><td>Company</td><td>Acme</td></tr>
      <tr><td>Job Role</td><td>{role}</td></tr>
      <tr><td>Qualification</td><td>{qualification}</td></tr>
      <tr><td>Salary / CTC</td><td>₹6.5 LPA</td></tr>
      <tr><td>Job Location</td><td>Hyderabad</td></tr>
      <tr><td>Last Date</td><td>{last_date}</td></tr>
    </table>
    </body></html>
    """


def test_parse_detail_extracts_fields_and_dates():
    candidate = parse_detail(
        _detail_html(
            qualification="B.E/B.Tech in Computer Science, Information Technology, Electronics"
        ),
        "https://feed.example/acme",
        "Feed",
        "https://feed.example/rss",
        "Acme Off Campus 2026 Drive for 2027 Batch",
        NOW,
        today=NOW.date(),
    )

    assert candidate is not None
    assert candidate.company_name == "Acme"
    assert candidate.role == "Software Engineer"
    assert {"CSE", "IT"} <= set(candidate.eligible_branches)
    assert {"ECE", "ELECTRONICS"} & set(candidate.eligible_branches)
    assert candidate.ctc == 6.5
    assert candidate.event_date_raw == "2026-11-24"
    assert candidate.registration_deadline_raw == "31 December 2026"
    assert candidate.institution == "Feed (Off-campus)"


def test_generic_engineering_degree_maps_to_all_branches():
    candidate = parse_detail(
        _detail_html(qualification="B.E/B.Tech"),
        "https://feed.example/acme",
        "Feed",
        "https://feed.example/rss",
        "Acme Off Campus 2026 Drive",
        NOW,
        today=NOW.date(),
    )

    assert candidate is not None
    assert candidate.eligible_branches == ["ALL_BRANCHES"]


def test_closed_and_expired_details_are_skipped():
    closed = parse_detail(
        "<html><body>Applications Closed<table><tr><td>Company</td><td>Acme</td></tr></table></body></html>",
        "https://feed.example/closed",
        "Feed",
        "https://feed.example/rss",
        "Acme Off Campus",
        NOW,
        today=NOW.date(),
    )
    expired = parse_detail(
        _detail_html(last_date="30 November 2026"),
        "https://feed.example/expired",
        "Feed",
        "https://feed.example/rss",
        "Acme Off Campus",
        NOW,
        today=date(2026, 12, 1),
    )
    assert closed is None
    assert expired is None


def test_non_technical_roles_are_skipped():
    candidate = parse_detail(
        _detail_html(role="Finance Analyst"),
        "https://feed.example/finance",
        "Feed",
        "https://feed.example/rss",
        "Acme Off Campus",
        NOW,
        today=NOW.date(),
    )
    assert candidate is None


def test_parse_feed_keeps_recent_offcampus_drive_only():
    xml = b"""<?xml version="1.0"?>
    <rss><channel>
      <item>
        <title>Acme Off Campus 2026 Drive for 2027 Batch</title>
        <link>https://feed.example/acme</link>
        <pubDate>Tue, 24 Nov 2026 10:00:00 +0000</pubDate>
        <category>Off Campus</category>
      </item>
      <item>
        <title>Old Corp Off Campus 2026 Drive</title>
        <link>https://feed.example/old</link>
        <pubDate>Thu, 01 Oct 2026 10:00:00 +0000</pubDate>
        <category>Off Campus</category>
      </item>
      <item>
        <title>Acme Walkin Drive 2026</title>
        <link>https://feed.example/walkin</link>
        <pubDate>Tue, 24 Nov 2026 10:00:00 +0000</pubDate>
        <category>Walkin</category>
      </item>
    </channel></rss>"""

    items = parse_feed(
        xml,
        "Feed",
        "https://feed.example/rss",
        now=NOW,
        recent_days=14,
    )

    assert len(items) == 1
    assert items[0]["url"] == "https://feed.example/acme"


class _Response:
    def __init__(self, text="", content=b""):
        self.text = text
        self.content = content

    def raise_for_status(self):
        return None


def test_collect_offcampus_candidates_uses_feed_and_detail_without_network():
    feed = b"""<?xml version="1.0"?>
    <rss><channel>
      <item>
        <title>Acme Off Campus 2026 Drive for 2027 Batch</title>
        <link>https://feed.example/acme</link>
        <pubDate>Tue, 24 Nov 2026 10:00:00 +0000</pubDate>
        <category>Off Campus</category>
      </item>
    </channel></rss>"""
    config = {
        "recent_days": 14,
        "sources": [
            {
                "name": "Feed",
                "type": "rss",
                "enabled": True,
                "urls": ["https://feed.example/rss"],
            }
        ],
    }

    def fetcher(url):
        if url == "https://feed.example/rss":
            return _Response(content=feed)
        return _Response(text=_detail_html())

    candidates, telemetry = collect_offcampus_candidates(
        now=NOW,
        recent_days=14,
        fetcher=fetcher,
        config=config,
    )

    assert len(candidates) == 1
    assert telemetry["candidates"] == 1
    assert telemetry["errors"] == []


def test_collect_offcampus_candidates_parses_html_listing_sources():
    listing = """
    <html><body>
      <a href="https://archive.example/job/acme">Acme Recruitment 2026 - Software Engineer</a>
    </body></html>
    """
    config = {
        "recent_days": 14,
        "sources": [
            {
                "name": "Archive",
                "type": "html_listing",
                "enabled": True,
                "urls": ["https://archive.example/jobs"],
                "exclude_url_parts": ["/category/"],
            }
        ],
    }

    def fetcher(url):
        if url == "https://archive.example/jobs":
            return _Response(text=listing)
        return _Response(text=_detail_html())

    candidates, telemetry = collect_offcampus_candidates(
        now=NOW,
        recent_days=14,
        fetcher=fetcher,
        config=config,
    )

    assert len(candidates) == 1
    assert candidates[0].event_url == "https://archive.example/job/acme"
    assert telemetry["details_fetched"] == 1


def test_source_config_is_external_and_valid():
    config = load_source_config()
    assert config["sources"]
    assert {source["type"] for source in config["sources"]} <= {
        "rss",
        "html_listing",
    }
