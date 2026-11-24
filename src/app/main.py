from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from contextlib import asynccontextmanager
from pathlib import Path
from src.storage.database import DatabaseManager
from src.config.settings import settings

import logging
logging.basicConfig(level=logging.INFO)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from src.orchestration.ingestion import Batch9Ingestion

db_manager = DatabaseManager()
scheduler = AsyncIOScheduler()

async def scheduled_ingestion():
    print("Starting scheduled pipeline run", flush=True)
    try:
        from src.orchestration.pipeline import PipelineOrchestrator
        from src.collectors.offcampus import collect_offcampus_candidates

        orchestrator = PipelineOrchestrator(
            db_manager, offcampus_collector=collect_offcampus_candidates
        )
        final_state = await orchestrator.run()
        print(f"Scheduled pipeline result: {final_state['telemetry']}", flush=True)
    except Exception as e:
        print(f"Scheduled pipeline failed: {e}", flush=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    await db_manager.connect()
    
    if settings.enable_scheduled_crawls:
        interval_seconds = settings.scheduler_interval_seconds
        scheduler.add_job(scheduled_ingestion, 'interval', seconds=interval_seconds)
        scheduler.start()
        print("APScheduler started", flush=True)
        
    yield
    
    if scheduler.running:
        scheduler.shutdown()
    await db_manager.disconnect()

app = FastAPI(title="Placement Intelligence API", version="0.1.0", lifespan=lifespan)

_UI_PATH = Path(__file__).resolve().parent / "static" / "outreach.html"


@app.get("/", include_in_schema=False)
@app.get("/ui", include_in_schema=False)
async def outreach_ui():
    if not _UI_PATH.is_file():
        raise HTTPException(status_code=404, detail="Outreach UI not found")
    return FileResponse(_UI_PATH, media_type="text/html")

from src.api.routes import leads, alerts, metrics, outreach
app.include_router(leads.router)
app.include_router(alerts.router, prefix="/alerts")
app.include_router(metrics.router)
app.include_router(outreach.router)

@app.get("/health")
async def health_check():
    return {"status": "ok"}

@app.get("/version")
async def get_version():
    return {"version": "0.1.0"}

@app.get("/health/db")
async def db_health_check():
    is_healthy = await db_manager.check_health()
    return {"status": "ok" if is_healthy else "error"}

