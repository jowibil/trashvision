from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field
from typing import Optional, Dict, Any, List
import uuid
from uuid import UUID
from datetime import datetime, date

class RegisterRequest(BaseModel):
    # extra="forbid": the app used to send a "role" field that this schema
    # silently dropped (the route hardcodes "community"). Silently ignoring an
    # unknown field hides that kind of drift; a 422 makes it visible. Nothing
    # else is allowed in a sign-up body either, so this closes the shape.
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    # Legal document version the client displayed (legal_content.dart /
    # legal.ts legalVersion). Required: consent is recorded, not just ticked.
    accepted_terms_version: str = Field(..., min_length=1, max_length=16)

class LoginRequest(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=128)

class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6)
    
class ForgotPasswordRequest(BaseModel):
        email: EmailStr

class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str
    new_password: str
    
    # py_schemas.py
class UserResponse(BaseModel):
    user_id: str
    name: str
    email: str
    role: str
    is_verified: bool = False

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
    
class AreaCreate(BaseModel):
    area_name: str
    boundary_coordinates: Dict[str, Any] = None
    description: Optional[str] = None
    

class ReportDetectionPublic(BaseModel):
    """One raw YOLO box for a verified report's photo (wire shape shared by
    PATCH /reports/{id}/status and GET /reports/{id} — design §5)."""
    waste_type: str
    confidence_score: float
    bbox_x1: float
    bbox_y1: float
    bbox_x2: float
    bbox_y2: float


class ReportPublic(BaseModel):
    report_id: uuid.UUID
    waste_type: str
    description: Optional[str]
    photo_url: Optional[str] 
    status: str
    # Per-report YOLO analysis state; 'pending' also covers pre-existing
    # verified reports with no backfill (design D11).
    analysis_status: str = "pending"
    timestamp: datetime
    reporter_name: str       
    latitude: float          
    longitude: float       
    class Config:
        from_attributes = True 


class ReportDetailResponse(ReportPublic):
    """GET /reports/{id}: ReportPublic + embedded detections (detail-on-demand,
    design §5.2 — list endpoints never carry detections)."""
    detections: List[ReportDetectionPublic] = []


class BulkDeleteRequest(BaseModel):
    report_ids: List[UUID]


class FlightCreate(BaseModel):
    flight_date: date
    pilot_name: str
    area_covered: Optional[str] = None
    notes: Optional[str] = None
    area_id: Optional[str] = None
    
class FlightResponse(BaseModel):
    flight_id: uuid.UUID
    flight_date: date
    pilot_name: str
    area_covered: Optional[str] = None
    notes: Optional[str] = None
    area_id: Optional[uuid.UUID] = None
    
    class Config:
        from_attributes = True


class FlightStats(BaseModel):
    """What the pipeline did with what was sent, for ONE flight.

    Deliberately not on FlightResponse: the list endpoint must not run an
    aggregate per row. Every count is a COUNT(*) over one flight's images;
    `images_pending` folds in `processing` so the number cannot read 0 while a
    worker holds a frame.

    `last_capture_at` is the newest frame's EXIF shutter time — a mission
    label, never activity. Activity is images.created_at.
    """

    images_total: int = 0
    images_done: int = 0
    images_pending: int = 0
    images_skipped: int = 0
    images_failed: int = 0
    detections_total: int = 0
    last_capture_at: Optional[datetime] = None