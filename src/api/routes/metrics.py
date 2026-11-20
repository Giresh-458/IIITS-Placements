from fastapi import APIRouter, Depends, HTTPException
import json
import os

router = APIRouter(prefix="/metrics", tags=["metrics"])

@router.get("/runs")
async def list_runs():
    runs = []
    try:
        with open("artifacts/run_history.jsonl", "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    runs.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return runs[::-1] # Newest first
    except OSError:
        return []

@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    try:
        with open("artifacts/run_history.jsonl", "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    run = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if run.get("run_id") == run_id:
                    return run
    except OSError:
        pass
    raise HTTPException(status_code=404, detail="Run not found")

@router.get("/telemetry")
async def get_telemetry():
    runs = await list_runs()
    if not runs:
        return {}
    return runs[0].get("telemetry", {})

@router.get("/sources/health")
async def get_source_health():
    # Read configured sources
    sources = []
    try:
        with open("artifacts/crawl_seed_registry.json", "r", encoding="utf-8") as f:
            sources = json.load(f)
    except (OSError, json.JSONDecodeError):
        return []
    
    # We could augment this with the latest crawl telemetry if we saved it globally,
    # or just return the sources and let the dashboard join it with the latest run telemetry.
    # The latest run telemetry contains `source_stats`.
    latest_run = None
    runs = await list_runs()
    if runs:
        latest_run = runs[0]
        
    health_data = []
    for s in sources:
        h = {
            "source_category": s.get("source_category"),
            "institution": s.get("institution"),
            "seed_url": s.get("seed_url"),
            "priority": s.get("priority", "UNKNOWN"),
            "health": "NOT_CRAWLED",
            "last_success": None,
            "last_failure": None,
            "events_found": 0,
            "pages_visited": 0,
            "stop_reason": None
        }
        
        if latest_run and "crawl_telemetry" in latest_run.get("telemetry", {}):
            crawl_tel = latest_run["telemetry"]["crawl_telemetry"]
            if isinstance(crawl_tel, str):
                try:
                    crawl_tel = json.loads(crawl_tel)
                except json.JSONDecodeError:
                    crawl_tel = {}
            if isinstance(crawl_tel, dict):
                source_stats = crawl_tel.get("source_stats", {})
                if s.get("institution") in source_stats:
                    st = source_stats[s.get("institution")]
                    h["pages_visited"] = st.get("pages_visited", 0)
                    h["stop_reason"] = st.get("stop_reason")
                    pages_succeeded = st.get("pages_succeeded", 0)

                    if pages_succeeded > 0 and h["stop_reason"] in (
                        None,
                        "BUDGET_EXHAUSTED",
                        "QUEUE_EXHAUSTED",
                    ):
                        h["health"] = "HEALTHY"
                        h["last_success"] = latest_run.get("completed_at")
                    elif pages_succeeded > 0 and h["stop_reason"] == "PARTIAL_REQUEST_FAILURES":
                        h["health"] = "DEGRADED"
                        h["last_failure"] = latest_run.get("completed_at")
                    elif h["stop_reason"] == "BLOCKED_OR_FORBIDDEN":
                        h["health"] = "BLOCKED_OR_FORBIDDEN"
                        h["last_failure"] = latest_run.get("completed_at")
                    elif h["stop_reason"] == "AUTHENTICATION_REQUIRED":
                        h["health"] = "DEGRADED"
                        h["last_failure"] = latest_run.get("completed_at")
                    elif pages_succeeded == 0 and h["stop_reason"]:
                        h["health"] = "FAILED"
                        h["last_failure"] = latest_run.get("completed_at")

        extraction = latest_run.get("extraction_telemetry", {}) if latest_run else {}
        candidates_by_source = extraction.get("candidates_by_source", {})
        h["events_found"] = candidates_by_source.get(s.get("institution"), 0)

        health_data.append(h)
    
    return health_data
