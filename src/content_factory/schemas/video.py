from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from content_factory.db.models.enums import ProcessingStatus, VideoOrigin, VideoStatus


class RenderRequestBody(BaseModel):
    template_id: str | None = Field(default=None, max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=200)


class ExternalVideoRegisterRequest(BaseModel):
    """Registration of an asset rendered outside this system (EXT-1).

    Every bound here is a real failure this rejects loudly at the edge
    rather than absorbing:

    - `asset_url` is capped at 500 to match `videos.asset_url`'s column
      width. Without the cap the DB truncates on write and the row ends up
      holding a URL that resolves to nothing, with no error raised anywhere.
    - `asset_url` must be http(s) for the same reason
      services/publishing_service.py raises AssetNotPubliclyHosted: a
      platform's servers fetch the asset themselves and can never reach a
      local path. Checking it here means the failure lands at registration
      instead of several steps later, mid-publish.
    - `sha256` is the digest of the asset bytes and doubles as the
      idempotency key, so its shape is enforced rather than trusted — a
      truncated or upper-case digest would silently miss the dedup lookup
      and create a second row for one asset.
    """

    asset_url: str = Field(max_length=500)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    duration_s: float = Field(gt=0)
    external_source: str = Field(max_length=64)
    thumbnail_url: str | None = Field(default=None, max_length=500)
    caption_style: str | None = Field(default=None, max_length=100)
    contains_ai_voice: bool = False
    contains_ai_visual: bool = False

    @field_validator("asset_url", "thumbnail_url")
    @classmethod
    def _must_be_public_http_url(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith(("http://", "https://")):
            raise ValueError(
                "must be a public http(s) URL — a platform's servers fetch this "
                "themselves and can never reach a local filesystem path"
            )
        return v


class QualityScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    originality_score: float | None
    retention_prediction_score: float | None
    policy_risk_score: float | None
    monetization_probability_score: float | None
    model_version: str
    computed_at: datetime


class ClipQualityScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hook_strength_score: float | None
    caption_coverage_score: float | None
    scene_alignment_score: float | None
    retention_prediction_score: float | None
    cta_quality_score: float | None
    speech_clarity_score: float | None
    model_version: str
    computed_at: datetime


class VideoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    script_id: int | None
    clip_id: int | None
    origin: VideoOrigin
    status: VideoStatus
    template_id: str | None
    render_status: ProcessingStatus
    asset_url: str | None
    thumbnail_url: str | None
    duration_s: float | None
    voice_id: str | None
    caption_style: str | None
    contains_ai_voice: bool
    contains_ai_visual: bool
    qc_status: str | None
    qc_notes: str | None = None
    created_at: datetime
    quality_score: QualityScoreOut | None = None
    clip_quality_score: ClipQualityScoreOut | None = None
