from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
from dependency import require_public
from models.trash_log import TrashLog
from models.detection import Detection
from models.report import Report
from models.area import Area
from services.insights_service import area_cci, area_cci_snapshot, severity_from_cci

from typing import Optional
from datetime import timezone, datetime, timedelta
import uuid

router = APIRouter()


def _parse_area_uuid(area_id: str) -> uuid.UUID:
    """400 for a malformed area id instead of an uncaught ValueError 500."""
    try:
        return uuid.UUID(area_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid area ID")


# SECURITY: log/summary reads are PUBLIC (product decision 2026-10: the web
# Dashboard browses logged-out via "Open Forecast"; /logs/summary also feeds
# the mobile profile screen for logged-in users).

@router.get("/")
def get_trash_logs(
    area_id: Optional[str] = None,
    db: Session = Depends(get_db),
    _user=Depends(require_public()),
):
    query = db.query(TrashLog)
    if area_id:
        query = query.filter(TrashLog.area_id == _parse_area_uuid(area_id))
    return query.order_by(TrashLog.last_updated.desc()).all()

@router.get("/summary")
def get_dashboard_summary(
    db: Session = Depends(get_db),
    _user=Depends(require_public()),
):
    total_detections = db.query(func.count(Detection.detection_id)).scalar() or 0

    frequent_query = db.query(
        Detection.waste_type,
        func.count(Detection.detection_id).label("material_count")
    ).group_by(Detection.waste_type)\
     .order_by(func.count(Detection.detection_id).desc())\
     .first()
    
    most_frequent_type = frequent_query.waste_type if frequent_query else "None Registered"

    hotspot_query = db.query(
        Area.area_name,
        func.count(Detection.detection_id).label("total_detections")
    ).join(Detection, Detection.area_id == Area.area_id)\
     .group_by(Area.area_id, Area.area_name)\
     .order_by(func.count(Detection.detection_id).desc())\
     .first()
     
    most_affected_area = hotspot_query.area_name if hotspot_query else "Clear Grid"

    hotspot_zones = []
    zones_query = db.query(
        Area.area_id,
        Area.area_name,
        func.count(Detection.detection_id).label("detection_count"),
        func.max(Detection.timestamp).label("latest_activity")
    ).outerjoin(Detection, Detection.area_id == Area.area_id)\
     .group_by(Area.area_id, Area.area_name)\
     .order_by(func.count(Detection.detection_id).desc())\
     .limit(4)\
     .all()

    for zone in zones_query:
        # Severity is the area's CCI (insights_service) — the same ruler the
        # map chip and the alert pipeline use, so a hotspot badge can never
        # disagree with the map. An area with no drawn boundary has no density
        # to rate, and severity_from_cci returns Low for it.
        detection_count = int(zone.detection_count or 0)
        severity = severity_from_cci(area_cci(db, zone.area_id, detection_count))

        formatted_date = zone.latest_activity.strftime("%B %d, %Y") if zone.latest_activity else "No Active Flight Data"

        hotspot_zones.append({
            "id": str(zone.area_id),
            "name": zone.area_name,
            "date": formatted_date,
            "severity": severity
        })

    weekly_trends = []
    now = datetime.now(timezone.utc)
    # Walk backward across the current calendar week offset
    for i in range(7):
        target_day = now - timedelta(days=(now.weekday() - i) % 7)
        start_of_day = datetime(target_day.year, target_day.month, target_day.day, 0, 0, 0, tzinfo=timezone.utc)
        end_of_day = datetime(target_day.year, target_day.month, target_day.day, 23, 59, 59, tzinfo=timezone.utc)
        
        day_sum = db.query(func.count(Detection.detection_id))\
                    .filter(Detection.timestamp.between(start_of_day, end_of_day)).scalar() or 0
        weekly_trends.append(int(day_sum))

    composition = []
    if total_detections > 0:
        comp_query = db.query(
            Detection.waste_type,
            func.count(Detection.detection_id).label("type_sum")
        ).group_by(Detection.waste_type)\
         .order_by(func.count(Detection.detection_id).desc())\
         .all()
        
        for row in comp_query:
            pct = (row.type_sum / total_detections) * 100
            composition.append({"type": row.waste_type, "percentage": round(pct, 1)})

    return {
        "total_detections": int(total_detections),
        "most_frequent_type": most_frequent_type,
        "most_affected_area": most_affected_area,
        "weekly_trends": weekly_trends,
        # Per-area CCI for the latest surveyed month — the dashboard's density
        # panel. weekly_trends is kept for the mobile home screen (it renders
        # the Mon–Sun chart); the web dashboard no longer uses it.
        "area_cci": area_cci_snapshot(db),
        "waste_composition": composition,
        "hotspot_zones": hotspot_zones
    }

@router.get("/{area_id}")
def get_logs_by_area(
    area_id: str,
    db: Session = Depends(get_db),
    _user=Depends(require_public()),
):
    return db.query(TrashLog).filter(
        TrashLog.area_id == _parse_area_uuid(area_id)
    ).order_by(TrashLog.last_updated.desc()).all()