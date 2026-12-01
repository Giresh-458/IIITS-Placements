"""Build the static GitHub Pages card site from the latest outreach artifacts."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_HTML = ROOT / "src" / "app" / "static" / "outreach.html"
SOURCE_DATA = ROOT / "artifacts" / "outreach_companies.json"
SITE_DIR = ROOT / "site"
DATA_DIR = SITE_DIR / "data"


def main() -> int:
    if not SOURCE_DATA.is_file():
        raise SystemExit(f"missing outreach data: {SOURCE_DATA}")
    html = SOURCE_HTML.read_text(encoding="utf-8")
    data = json.loads(SOURCE_DATA.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise SystemExit("outreach_companies.json is empty; refusing to publish")

    injection = (
        '<script>window.OUTREACH_DATA_URL = "./data/outreach_companies.json";</script>\n'
    )
    if "</head>" not in html:
        raise SystemExit("outreach.html has no </head>")
    html = html.replace("</head>", injection + "</head>", 1)

    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    DATA_DIR.mkdir(parents=True)
    (SITE_DIR / "index.html").write_text(html, encoding="utf-8")
    (SITE_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (DATA_DIR / "outreach_companies.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (DATA_DIR / "generated_at.json").write_text(
        json.dumps(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "company_count": len(data),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"site built: {SITE_DIR} ({len(data)} companies)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
