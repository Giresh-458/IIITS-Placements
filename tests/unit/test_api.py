import pytest
import json
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from src.app.main import app, db_manager

@pytest.fixture
async def temp_db():
    db_manager.db_url = "sqlite+aiosqlite:///:memory:"
    await db_manager.connect()
    from src.storage.models.outreach import Base
    async with db_manager.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield db_manager
    await db_manager.disconnect()

@pytest.mark.asyncio
async def test_health_endpoints(temp_db):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        
        response = await client.get("/health/db")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

@pytest.mark.asyncio
async def test_lead_list_pagination(temp_db):
    from src.storage.models.outreach import OutreachLead
    async with db_manager.session_maker() as session:
        for i in range(5):
            lead = OutreachLead(
                canonical_event_id=f"test_event_{i}",
                company_name=f"Company {i}",
                branches=json.dumps([]),
                outreach_priority="P2",
                outreach_readiness="READY",
                contact_status="NO_VERIFIED_PHONE",
                verified_contact_ids=json.dumps([]),
                source_lineage=json.dumps({}),
                snapshot_id="snap1"
            )
            session.add(lead)
        await session.commit()
        
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/leads?page=1&page_size=2")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 5
        assert len(data["items"]) == 2
        
        response = await client.get("/leads?company=Company 3")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["company_name"] == "Company 3"

@pytest.mark.asyncio
async def test_lead_branch_filter_and_status_audit(temp_db):
    from src.storage.models.outreach import AuditLog, OutreachLead

    async with db_manager.session_maker() as session:
        session.add(
            OutreachLead(
                canonical_event_id="branch_event",
                company_name="Branch Company",
                branches=json.dumps(["CSE", "IT"]),
                outreach_priority="P2",
                outreach_readiness="READY",
                contact_status="NO_VERIFIED_PHONE",
                verified_contact_ids=json.dumps([]),
                source_lineage=json.dumps({}),
                snapshot_id="snap1",
            )
        )
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/leads?branch=CSE")
        assert response.status_code == 200
        assert response.json()["total"] == 1

        response = await client.get("/leads?branch=ECE")
        assert response.status_code == 200
        assert response.json()["total"] == 0

        response = await client.patch("/leads/branch_event/status?status=CONTACTED")
        assert response.status_code == 200
        assert response.json()["outreach_status"] == "CONTACTED"

    async with db_manager.session_maker() as session:
        result = await session.execute(
            select(AuditLog).where(AuditLog.entity_id == "branch_event")
        )
        audit = result.scalar_one()
        assert json.loads(audit.previous_state)["outreach_status"] == "NEW"
        assert json.loads(audit.new_state)["outreach_status"] == "CONTACTED"


@pytest.mark.asyncio
async def test_outreach_endpoints(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    companies = [
        {
            "company": "Alpha Corp",
            "cse_fit": True,
            "ece_fit": False,
            "best_ctc_lpa": 10.0,
            "branches": ["CSE"],
            "source_colleges": ["College A"],
            "most_recent_drive": {"event_date": "2026-11-18", "freshness": "RECENT_15D"},
            "contact_status": "NO_CONTACT_FOUND",
        }
    ]
    (artifacts / "outreach_companies.json").write_text(
        json.dumps(companies), encoding="utf-8"
    )
    (artifacts / "outreach_companies.csv").write_text(
        "company,cse_fit\nAlpha Corp,True\n", encoding="utf-8"
    )
    (artifacts / "outreach_review.json").write_text("[]", encoding="utf-8")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/outreach/companies")
        assert response.status_code == 200
        assert response.json()[0]["company"] == "Alpha Corp"

        response = await client.get("/outreach/review")
        assert response.status_code == 200
        assert response.json() == []

        response = await client.get("/outreach/companies/export")
        assert response.status_code == 200
        assert "Alpha Corp" in response.text


@pytest.mark.asyncio
async def test_source_health_uses_extraction_counts(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "crawl_seed_registry.json").write_text(
        json.dumps(
            [
                {
                    "institution": "Source A",
                    "seed_url": "https://a.example/notices",
                    "source_category": "P0_DIRECT_EVENT_FEED",
                },
                {
                    "institution": "Source B",
                    "seed_url": "https://b.example/notices",
                    "source_category": "P0_DIRECT_EVENT_FEED",
                },
                {
                    "institution": "Source C",
                    "seed_url": "https://c.example/notices",
                    "source_category": "P1_REFERENCE_ONLY",
                },
            ]
        ),
        encoding="utf-8",
    )
    run = {
        "run_id": "run_1",
        "completed_at": "2026-11-20T00:00:00",
        "telemetry": {
            "crawl_telemetry": {
                "source_stats": {
                    "Source A": {
                        "pages_visited": 2,
                        "pages_succeeded": 2,
                        "stop_reason": None,
                    },
                    "Source B": {
                        "pages_visited": 1,
                        "pages_succeeded": 0,
                        "stop_reason": "AUTHENTICATION_REQUIRED",
                    },
                }
            }
        },
        "extraction_telemetry": {"candidates_by_source": {"Source A": 3}},
    }
    (artifacts / "run_history.jsonl").write_text(
        "not valid json\n" + json.dumps(run) + "\n", encoding="utf-8"
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/metrics/sources/health")

    assert response.status_code == 200
    by_name = {item["institution"]: item for item in response.json()}
    assert by_name["Source A"]["events_found"] == 3
    assert by_name["Source A"]["health"] == "HEALTHY"
    assert by_name["Source B"]["events_found"] == 0
    assert by_name["Source B"]["health"] == "DEGRADED"
    assert by_name["Source C"]["health"] == "NOT_CRAWLED"


@pytest.mark.asyncio
async def test_stats_and_exports(temp_db):
    from src.storage.models.outreach import OutreachLead
    async with db_manager.session_maker() as session:
        for i in range(2):
            lead = OutreachLead(
                canonical_event_id=f"export_test_event_{i}",
                company_name=f"ExpCompany {i}",
                branches=json.dumps([]),
                temporal_status="ACTIVE_OPPORTUNITY",
                outreach_priority="P2",
                outreach_readiness="READY",
                contact_status="NO_VERIFIED_PHONE",
                verified_contact_ids=json.dumps([]),
                source_lineage=json.dumps({"event_id": f"e{i}"}),
                snapshot_id="snap1"
            )
            session.add(lead)
        await session.commit()
        
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/leads/stats/summary")
        assert res.status_code == 200
        data = res.json()
        assert data["total_leads"] >= 2
        assert "P2" in data["by_priority"]
        
        res = await client.get("/leads/export/active_opportunities")
        assert res.status_code == 200
        assert "ExpCompany 0" in res.text
        assert "ExpCompany 1" in res.text
