from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Query, Request
from sqlalchemy.orm import Session
from database import get_db
from dependency import require_role, require_public, limiter
from models.report import Report
from models.user import User
from services.cloudinary_service import upload_image
import uuid
from datetime import datetime, timezone
from typing import Optional, List
from geoalchemy2 import WKTElement
from geoalchemy2.shape import to_shape
from routes.helper.utils import ReportPublic, BulkDeleteRequest, ReportDetailResponse
from services.geo_assign import resolve_area_for_point
from services.report_inference_service import (
    run_report_analysis,
    report_detection_payloads,
)

router = APIRouter()

# MIGRATION DIAGNOSTIC (2026-10-31, temporary): mobile report submits have
# returned a bare 400 since the Railway cutover and FastAPI never logs the
# detail, so the failing validation rule is invisible. This helper mirrors
# the 400 raise AND prints the reason to the service log, making the exact
# rejection visible in `railway logs`. Remove once the cause is found.
def _reject(detail: str) -> HTTPException:
    print(f"[reports] rejecting submit: {detail}")
    return HTTPException(status_code=400, detail=detail)

# SECURITY: GET / (community feed read) and GET /{report_id} (detail, incl.
# YOLO boxes) are PUBLIC per product decision # 2026-10 — the web portal's
# Reports page and map-pin popups are browsable logged-out via "Open
# Forecast". Anonymous detail reads report "Community Citizen" as reporter;
# authenticated reads keep the real name. Everything else still requires a
# valid JWT: submit is guest-level (the app's
# core community-reporting flow), status changes and bulk deletes are
# admin-only (web AuthReport page). User-specific report history keeps a
# mandatory JWT — it is inherently personal data.

@router.post("/", response_model=ReportPublic, status_code=201)
# SECURITY (audit 2026-10-28): the citizen-write hot path had NO rate limit —
# one account could flood the feed/map and Cloudinary storage with unlimited
# reports. 5/minute per IP is well above real usage but stops bulk spam.
@limiter.limit("5/minute")
async def submit_report(
    request: Request,
    # waste_type is no longer client-authored: the real classification is the
    # YOLO model's job (runs at verification, report_inference_service.py).
    # The column stays NOT NULL so we still persist a value — the mobile form
    # sends this neutral placeholder, and map-pin labels / TrashLog rollups
    # read this same column until verification refreshes it from the model.
    waste_type: str = Form("unclassified"),
    latitude: float = Form(...),
    longitude: float = Form(...),
    area_id: Optional[str] = Form(None),
    client_report_id: Optional[str] = Form(None),
    photo: UploadFile = File(None),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    user=Depends(require_role("guest")),
):

    # SECURITY (Pre-Deployment Checklist): server-side input validation —
    # coordinates bounded to the map's domain, UUIDs parsed into clean 400s
    # (they previously surfaced as uncaught ValueError → 500), and a
    # description cap so one request can't blob the feed.
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise _reject("Latitude/longitude out of range")
    try:
        client_uuid = uuid.UUID(client_report_id) if client_report_id else None
    except ValueError:
        raise _reject(f"Invalid client_report_id: {client_report_id!r}")
    try:
        resolved_area_id = uuid.UUID(area_id) if area_id else None
    except ValueError:
        raise _reject(f"Invalid area_id: {area_id!r}")
    if description and len(description) > 2000:
        raise _reject("Description too long (max 2000 characters)")

    if resolved_area_id is None:
        resolved_area = resolve_area_for_point(db, latitude, longitude)
        if resolved_area is not None:
            resolved_area_id = resolved_area.area_id

    if client_uuid:
        existing = (
            db.query(Report)
            .filter(Report.client_report_id == client_uuid)
            .first()
        )
        if existing:
            return existing

    photo_url = None
    if photo:
        photo_url = await upload_image(photo)

    geom_point = f"POINT({longitude} {latitude})"

    report = Report(
        waste_type=waste_type,
        geom=WKTElement(geom_point, srid=4326),
        user_id=user.user_id,
        client_report_id=client_uuid,
        area_id=resolved_area_id,
        photo_url=photo_url,
        description=description,
        timestamp=datetime.now(timezone.utc),
        status="pending",
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    # Report.latitude/longitude (and reporter_name) are read-only @property
    # getters derived from geom / the user relationship — assigning to them
    # raised "property has no setter" right after commit, so every POST
    # returned a 500 even though the row was saved. The properties already
    # compute the coordinates from the geometry that was just written, so
    # nothing needs to be set here.
    return report

@router.get("/", response_model=List[ReportPublic])
def get_all_reports(
    status: Optional[str] = None,
    area_id: Optional[str] = None,
    # Default raised 10 → 200: the old default silently capped every consumer
    # that omitted limit (web map's community layer + Reports page), dropping
    # the oldest verified reports from the map/feed with no error anywhere.
    # 200 matches what the mobile map layer already requests explicitly, so
    # both platforms now agree on the ceiling. Bounds mirror detections.py's
    # page-size guard; callers can still send an explicit (smaller) limit.
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _user=Depends(require_public()),
):
    query = db.query(Report)
    if status:
        query = query.filter(Report.status == status)
    if area_id:
        query = query.filter(Report.area_id == uuid.UUID(area_id))
        
    results = query.order_by(Report.timestamp.desc()).limit(limit).offset(offset).all()
    
    response_payload = []
    for report in results:
        # Extract coordinates safely from geoalchemy spatial point
        lat, lng = 0.0, 0.0
        if report.geom:
            geom = to_shape(report.geom)
            lat = geom.y
            lng = geom.x
            
        # FIXED: Pack parameters cleanly into dictionaries to bypass read-only SQLAlchemy attributes
        # Also injects the 'reporter_name' field to ensure the ReportPublic validation passes.
        response_payload.append({
            "report_id": report.report_id,
            "waste_type": report.waste_type,
            "user_id": report.user_id,
            "area_id": report.area_id,
            "photo_url": report.photo_url,
            "description": report.description,
            "status": report.status,
            "timestamp": report.timestamp,
            "latitude": lat,
            "longitude": lng,
            "reporter_name": "Community Citizen"  # Match schema requirement safely
        })
            
    return response_payload

@router.get("/user/{user_id}", response_model=List[ReportPublic])
def get_reports_by_user(
    user_id: str,
    # PAGE-SIZE (checklist/performance): mirrors get_all_reports — 200 default
    # ceiling that matches the mobile map layer's explicit request, explicit
    # smaller limits allowed. The endpoint had NO cap before perfection.
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(require_role("guest")),
):
    try:
        target_user_id = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid UUID format")

    # SECURITY (checklist/authorization): report history is personal data —
    # a guest may only read their own history; admins may read anyone's.
    # (test-the-authority box: a normal user cannot reach another user's data.)
    if user.role.lower() != "admin" and user.user_id != target_user_id:
        raise HTTPException(status_code=403, detail="Forbidden")

    query_results = db.query(Report, User.name).join(
        User, Report.user_id == User.user_id
    ).filter(
        Report.user_id == target_user_id
    ).order_by(Report.timestamp.desc()).limit(limit).offset(offset).all()
    
    response_payload = []
    for report, user_name in query_results:
        lat, lng = 0.0, 0.0
        if report.geom:
            geom = to_shape(report.geom)
            lat = geom.y
            lng = geom.x
            
        response_payload.append({
            "report_id": report.report_id,
            "waste_type": report.waste_type,
            "user_id": report.user_id,
            "area_id": report.area_id,
            "photo_url": report.photo_url,
            "description": report.description,
            "status": report.status,
            "timestamp": report.timestamp,
            "latitude": lat,
            "longitude": lng,
            "reporter_name": user_name  
        })
            
    return response_payload

@router.get("/{report_id}", response_model=ReportDetailResponse)
def get_report(
    report_id: str,
    db: Session = Depends(get_db),
    viewer=Depends(require_public("guest")),
):
    # A malformed id is a client error, not a server error: parse it here so
    # GET /reports/not-a-uuid answers 400 instead of an uncaught ValueError 500.
    try:
        report_uuid = uuid.UUID(report_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid report ID")

    report = db.query(Report).filter(
        Report.report_id == report_uuid
    ).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
        
    lat, lng = 0.0, 0.0
    if report.geom:
        geom = to_shape(report.geom)
        lat = geom.y
        lng = geom.x
        
    # Detail-on-demand: detections are embedded ONLY here, never in the list
    # endpoints (design §5.2). Public read — the modal fetches this while the
    # viewer is logged out (require_public: anonymous OK, guests+ checked).
    # Anonymous viewers get the same "Community Citizen" anonymization the
    # public list applies; authenticated viewers keep the real reporter name
    # (admin detail view historically relied on it).
    return {
        "report_id": report.report_id,
        "waste_type": report.waste_type,
        "user_id": report.user_id,
        "area_id": report.area_id,
        "photo_url": report.photo_url,
        "description": report.description,
        "status": report.status,
        "analysis_status": report.analysis_status or "pending",
        "timestamp": report.timestamp,
        "latitude": lat,
        "longitude": lng,
        "reporter_name": report.reporter_name if viewer else "Community Citizen",
        "detections": report_detection_payloads(db, report.report_id),
    }

@router.patch("/{report_id}/status")
def update_report_status(
    report_id: str,
    status: str,
    db: Session = Depends(get_db),
    _admin=Depends(require_role("admin")),
):
    if status not in ["pending", "verified", "rejected"]:
        raise HTTPException(status_code=400, detail="Invalid status value")
    report = db.query(Report).filter(Report.report_id == uuid.UUID(report_id)).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    report.status = status
    db.commit()

    # Verified → run YOLO analysis on the photo (design §5.1). Sync under a
    # semaphore today; the execute_analysis seam makes the async swap later
    # mechanical. Inference failures NEVER demote the report: the PATCH stays
    # 200 and 'analysis_status' reports the outcome ('failed' → admin toasts,
    # UI shows 'AI analysis unavailable').
    detections = []
    if status == "verified":
        analysis_status = run_report_analysis(db, report_id)
        detections = report_detection_payloads(db, report_id)

        # The model is now the authoritative classifier: replace the
        # submission placeholder with the highest-confidence detection's class
        # so map-pin labels and TrashLog rollups (log_service groups verified
        # Report.waste_type) reflect what the photo actually contains.
        # Zero boxes (clean photo) or a failed run leave the placeholder — no
        # fabricated classification (D3: analysis never gates verification).
        if detections:
            best = max(detections, key=lambda d: d["confidence_score"])
            report.waste_type = best["waste_type"]
            db.commit()
    else:
        analysis_status = report.analysis_status or "pending"

    # Existing web client reads only 'new_status' → additive, non-breaking.
    return {
        "message": "success",
        "new_status": report.status,
        "analysis_status": analysis_status,
        "detections": detections,
    }

@router.delete("/bulk")
def bulk_delete_reports(
    data: BulkDeleteRequest,
    db: Session = Depends(get_db),
    _admin=Depends(require_role("admin")),
):
    db.query(Report).filter(Report.report_id.in_(data.report_ids)).delete(synchronize_session=False)
    db.commit()
    return {"message": "Purged successfully"}