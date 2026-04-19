"""
Web API for the Bibliometric Profile Builder.

Run from project root:
    uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

Then open http://127.0.0.1:8000 in a browser.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from typing import Any, Dict, List, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from config import config
from exporter import ExcelExporter
from models import ResearcherProfile
from profile_builder import BibliometricProfileBuilder

_executor = ThreadPoolExecutor(max_workers=2)
_jobs_lock = Lock()
_jobs: Dict[str, "JobRecord"] = {}


@dataclass
class JobRecord:
    id: str
    status: str  # pending | running | completed | failed
    scholar_url: str
    publication_limit: Optional[int]
    use_proxy: bool
    enrich_crossref: bool
    enrich_scopus: bool
    enrich_semantic_scholar: bool
    message: str = ""
    error: Optional[str] = None
    profile: Optional[ResearcherProfile] = None


class CreateJobRequest(BaseModel):
    scholar_url: str = Field(..., min_length=3, description="Google Scholar profile URL or author ID")
    publication_limit: Optional[int] = Field(default=None, ge=1)
    use_proxy: bool = False
    enrich_crossref: bool = True
    enrich_scopus: bool = True
    enrich_semantic_scholar: bool = True


class ExportExcelRequest(BaseModel):
    publication_fields: List[str] = Field(..., min_length=1)
    include_profile_sheet: bool = True
    include_summary_sheet: bool = True
    year_from: Optional[int] = Field(
        default=None,
        ge=1900,
        le=2100,
        description="Minimum publication year (inclusive); omit for no lower bound",
    )
    year_to: Optional[int] = Field(
        default=None,
        ge=1900,
        le=2100,
        description="Maximum publication year (inclusive); omit for 'present' / no upper bound",
    )

    @model_validator(mode="after")
    def year_order(self) -> "ExportExcelRequest":
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise ValueError("year_from must be less than or equal to year_to")
        return self


def _run_build_job(job_id: str) -> None:
    with _jobs_lock:
        rec = _jobs.get(job_id)
        if not rec:
            return
        rec.status = "running"
        rec.message = "Fetching Google Scholar profile and enriching data…"
        scholar_url = rec.scholar_url
        publication_limit = rec.publication_limit
        use_proxy = rec.use_proxy
        enrich_crossref = rec.enrich_crossref
        enrich_scopus = rec.enrich_scopus
        enrich_semantic_scholar = rec.enrich_semantic_scholar

    try:
        scopus_key = (config.SCOPUS_API_KEY or "").strip() or None
        ss_key = (config.SEMANTIC_SCHOLAR_API_KEY or "").strip() or None
        mailto = (config.CROSSREF_MAILTO or "").strip() or None

        builder = BibliometricProfileBuilder(
            use_proxy=use_proxy,
            scopus_api_key=scopus_key,
            semantic_scholar_api_key=ss_key,
            crossref_email=mailto,
        )
        profile = builder.build_profile(
            scholar_url=scholar_url,
            publication_limit=publication_limit,
            enrich_crossref=enrich_crossref,
            enrich_scopus=enrich_scopus,
            enrich_semantic_scholar=enrich_semantic_scholar,
            verbose=False,
        )
        with _jobs_lock:
            r = _jobs.get(job_id)
            if not r:
                return
            if not profile:
                r.status = "failed"
                r.error = "Could not fetch Google Scholar profile."
                r.message = "Failed."
                return
            r.profile = profile
            r.status = "completed"
            r.message = "Profile ready. Choose Excel columns and download."
    except Exception as e:
        with _jobs_lock:
            r = _jobs.get(job_id)
            if r:
                r.status = "failed"
                r.error = str(e)
                r.message = "Build failed."


app = FastAPI(
    title="Bibliometric Profile Builder API",
    description="Build a profile from Google Scholar, then export Excel with chosen columns (no re-scrape).",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/jobs", response_model=dict)
def create_job(body: CreateJobRequest) -> dict:
    job_id = str(uuid.uuid4())
    rec = JobRecord(
        id=job_id,
        status="pending",
        scholar_url=body.scholar_url.strip(),
        publication_limit=body.publication_limit,
        use_proxy=body.use_proxy,
        enrich_crossref=body.enrich_crossref,
        enrich_scopus=body.enrich_scopus,
        enrich_semantic_scholar=body.enrich_semantic_scholar,
        message="Queued.",
    )
    with _jobs_lock:
        _jobs[job_id] = rec
    _executor.submit(_run_build_job, job_id)
    return {"job_id": job_id, "status": "pending"}


@app.get("/api/jobs/{job_id}", response_model=dict)
def get_job(job_id: str) -> dict:
    with _jobs_lock:
        rec = _jobs.get(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found.")

    out: Dict[str, Any] = {
        "job_id": rec.id,
        "status": rec.status,
        "message": rec.message,
        "error": rec.error,
    }
    if rec.status == "completed" and rec.profile:
        pubs = rec.profile.publications
        years = [p.year for p in pubs if p.year is not None]
        out["researcher_name"] = rec.profile.name
        out["publication_count"] = len(pubs)
        out["publication_fields"] = ExcelExporter.list_publication_field_options()
        out["sheet_options"] = ExcelExporter.list_sheet_options()
        out["year_range_hint"] = {
            "min_year": min(years) if years else None,
            "max_year": max(years) if years else None,
        }
    return out


@app.post("/api/jobs/{job_id}/export")
def export_excel(
    job_id: str,
    body: ExportExcelRequest,
    background_tasks: BackgroundTasks,
) -> FileResponse:
    with _jobs_lock:
        rec = _jobs.get(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found.")
    if rec.status != "completed" or not rec.profile:
        raise HTTPException(status_code=400, detail="Job is not completed yet.")

    allowed = {c["id"] for c in ExcelExporter.list_publication_field_options()}
    unknown = set(body.publication_fields) - allowed
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown publication field ids: {sorted(unknown)}",
        )

    exporter = ExcelExporter()
    fd, path = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    try:
        exporter.export(
            rec.profile,
            output_path=path,
            publication_fields=body.publication_fields,
            include_profile_sheet=body.include_profile_sheet,
            include_summary_sheet=body.include_summary_sheet,
            year_from=body.year_from,
            year_to=body.year_to,
        )
    except ValueError as e:
        os.remove(path)
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        if os.path.isfile(path):
            os.remove(path)
        raise HTTPException(status_code=500, detail=str(e)) from e

    def _unlink_temp(p: str) -> None:
        try:
            if os.path.isfile(p):
                os.remove(p)
        except OSError:
            pass

    background_tasks.add_task(_unlink_temp, path)

    safe = "".join(c for c in rec.profile.name if c.isalnum() or c in (" ", "-", "_")).strip()
    safe = safe.replace(" ", "_") or "bibliometric_profile"
    filename = f"{safe}_bibliometric_profile.xlsx"

    return FileResponse(
        path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


_STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
if os.path.isdir(_STATIC_DIR):
    app.mount("/", StaticFiles(directory=_STATIC_DIR, html=True), name="static")
