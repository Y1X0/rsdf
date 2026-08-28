"""Registration of a finished asset rendered outside this system (EXT-1).

Why this exists at all: every publish path in this codebase needs a `Video`
row, and `publications.py` will only publish one whose `status` is
APPROVED. Before EXT-1 a `Video` could only come from a Script (the
AI-written-from-scratch pipeline) or a Clip (the montage pipeline) — "exactly
one of the two", per db/models/video.py. An asset produced by an external
renderer (auto-reel, Y1X0/Editor) is neither, so there was no way to get one
into the system at all, no matter how correct the asset was.

Two deliberate limits on what this does:

1. **It creates a RENDERED row, never an APPROVED one.** Registration is
   not approval. The row still has to go through the same
   services/review_service.py gate as every other video, which is what
   records *who* approved it and when. Letting an external caller register
   a publishable video in one call would make the registration credential
   equivalent to a publish credential — the existing human review gate
   (goal #6) is the whole reason it isn't.

2. **It is idempotent on the asset digest.** The producing workflow may
   retry — a network drop after the row was created but before the response
   was read is the ordinary case, not an exotic one. Keyed on the digest of
   the bytes rather than a caller-supplied token, so a genuine replay of the
   same asset converges on the same row instead of creating a second Video
   that could then be published as a duplicate post.
"""

from content_factory.db.models.enums import ProcessingStatus, VideoOrigin, VideoStatus
from content_factory.db.models.video import Video
from content_factory.logging_config import get_logger

from datetime import UTC, datetime

from sqlalchemy.orm import Session

logger = get_logger(__name__)


def register_external_video(
    db: Session,
    *,
    asset_url: str,
    sha256: str,
    duration_s: float,
    external_source: str,
    thumbnail_url: str | None = None,
    caption_style: str | None = None,
    contains_ai_voice: bool = False,
    contains_ai_visual: bool = False,
) -> tuple[Video, bool]:
    """Register an externally-rendered asset, returning `(video, created)`.

    `created` is False when an existing row for this digest was returned —
    the caller distinguishes 201 from 200 with it.
    """
    existing = (
        db.query(Video).filter(Video.external_asset_sha256 == sha256).one_or_none()
    )
    if existing is not None:
        if existing.asset_url != asset_url:
            # Same bytes at a different URL. Not an error: the producing
            # workflow writes a fresh key per run (its keys carry the run id),
            # so a re-run of the same source legitimately lands identical
            # bytes at a new URL. The first URL is kept because it is the one
            # already referenced by anything downstream; logged because a
            # digest collision across genuinely different assets would show up
            # here first.
            logger.info(
                "external_video_replay_different_url",
                video_id=existing.id,
                stored_asset_url=existing.asset_url,
                supplied_asset_url=asset_url,
            )
        logger.info("external_video_replay", video_id=existing.id, sha256=sha256)
        return existing, False

    now = datetime.now(UTC)
    video = Video(
        origin=VideoOrigin.EXTERNAL,
        # RENDERED, not APPROVED — see this module's docstring.
        status=VideoStatus.RENDERED,
        render_status=ProcessingStatus.COMPLETED,
        render_requested_at=now,
        render_completed_at=now,
        asset_url=asset_url,
        thumbnail_url=thumbnail_url,
        duration_s=duration_s,
        caption_style=caption_style,
        contains_ai_voice=contains_ai_voice,
        contains_ai_visual=contains_ai_visual,
        external_source=external_source,
        external_asset_sha256=sha256,
    )
    db.add(video)
    db.flush()
    logger.info(
        "external_video_registered",
        video_id=video.id,
        external_source=external_source,
        sha256=sha256,
        duration_s=duration_s,
    )
    return video, True
