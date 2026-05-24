from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List
from datetime import datetime, timezone
import uuid


# ── Auth Models ──
class UserRegister(BaseModel):
    name: str
    email: str
    password: str

class UserLogin(BaseModel):
    email: str
    password: str

class UserOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(alias="_id", default="")
    name: str = ""
    email: str = ""
    role: str = "pending"
    status: str = "active"
    tasks_completed: int = 0
    tasks_rejected: int = 0
    performance_score: float = 100
    created_at: str = ""

class RoleUpdate(BaseModel):
    # Backwards-compatible: callers may send either a single role string
    # OR a list of roles. The new multi-role flow uses ``roles``; the
    # legacy single-role flow uses ``role``.
    role: Optional[str] = None
    roles: Optional[List[str]] = None

class StatusUpdate(BaseModel):
    status: str  # active, inactive


# ── Video Discovery Models ──
class VideoDiscoveryRequest(BaseModel):
    category: str
    subcategory: str
    description: str
    max_results: int = Field(default=20, ge=1, le=5000)

class CandidateVideoOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = ""
    video_id: str = ""
    youtube_url: str = ""
    title: str = ""
    channel_name: str = ""
    duration: float = 0
    resolution: str = ""
    fps: float = 0
    audio_sample_rate: int = 0
    aspect_ratio: str = ""
    category: str = ""
    subcategory: str = ""
    description: str = ""
    status: str = "NEW"
    thumbnail_url: str = ""
    created_at: str = ""


# ── Task Models ──
class TaskAssignRequest(BaseModel):
    category: str
    subcategory: str
    description: str

class VideoReviewAction(BaseModel):
    action: str  # approve, reject
    reject_reason: Optional[str] = None
    reject_comment: Optional[str] = None

class TrimRequest(BaseModel):
    trim_start: float
    trim_end: float

class MetadataForm(BaseModel):
    topic: str
    prompt: str
    resolution: str = "1920x1080"
    duration: str = ""
    fps: str = "30"
    style: str = "Precise"

class PromptSubmit(BaseModel):
    prompt: str

class LinterResult(BaseModel):
    passed: bool = False
    errors: List[dict] = []

class BypassRequest(BaseModel):
    reason: str
    comments: str = ""


# ── QR Models ──
class QRReviewAction(BaseModel):
    action: str  # approve, reject_prompt, reject_video
    remarks: str = ""
    # Optional QR edits applied before approval. When the QR fixes a
    # typo / improves a prompt and clicks Approve, these fields carry
    # the edited values so the saved record reflects the fix.
    prompt: Optional[str] = None
    topic: Optional[str] = None
    style: Optional[str] = None


# ── Export Models ──
class ExportRequest(BaseModel):
    format: str = "csv"  # csv, xlsx
    filters: Optional[dict] = None


# ── Audit Models ──
class AuditLog(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str = ""
    user_email: str = ""
    action: str = ""
    details: str = ""
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# ── Google Drive Models ──
class ServiceAccountUpload(BaseModel):
    service_account_json: dict
