import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

router = APIRouter(prefix="/outreach", tags=["outreach"])

_COMPANIES_JSON = Path("artifacts/outreach_companies.json")
_COMPANIES_CSV = Path("artifacts/outreach_companies.csv")
_REVIEW_JSON = Path("artifacts/outreach_review.json")


def _load_json(path: Path):
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


@router.get("/companies")
async def list_outreach_companies():
    return _load_json(_COMPANIES_JSON)


@router.get("/review")
async def list_outreach_review():
    return _load_json(_REVIEW_JSON)


@router.get("/companies/export")
async def export_outreach_companies():
    if not _COMPANIES_CSV.is_file():
        raise HTTPException(status_code=404, detail="Outreach CSV not found")
    return PlainTextResponse(
        _COMPANIES_CSV.read_text(encoding="utf-8"), media_type="text/csv"
    )
