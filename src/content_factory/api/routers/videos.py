"""Registration of externally-rendered assets (EXT-1).

Separate from clips.py and content.py because it is neither pipeline: this
route takes a finished asset that some other system produced and gives it a
`Video` row so the existing review -> publish path can carry it the rest of
the way. Requires the operator role, matching every other mutating route.
"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from content_factory.api.deps import get_db
from content_factory.api.serializers import to_video_out
from content_factory.auth.dependencies import require_operator
from content_factory.logging_config import get_logger
from content_factory.schemas.video import ExternalVideoRegisterRequest, VideoOut
from content_factory.services import external_video_service

logger = get_logger(__name__)

router = APIRouter(tags=["videos"])


@router.post("/videos/external", response_model=VideoOut, status_code=201)
def register_external_video(
    payload: ExternalVideoRegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
    _principal: dict = Depends(require_operator),
) -> VideoOut:
    """Register an asset rendered outside this system, by public URL.

    Returns 201 with the new row, or **200** with the existing row when this
    digest was already registered — a replay of the producing workflow is
    the ordinary case, not an error, and must not create a second Video that
    could be published as a duplicate post.

    The row is created RENDERED, never APPROVED: it still goes through
    `POST /videos/{id}/review` like every other video before
    `POST /videos/{id}/publish` will accept it.
    """
    video, created = external_video_service.register_external_video(
        db,
        asset_url=payload.asset_url,
        sha256=payload.sha256,
        duration_s=payload.duration_s,
        external_source=payload.external_source,
        thumbnail_url=payload.thumbnail_url,
        caption_style=payload.caption_style,
        contains_ai_voice=payload.contains_ai_voice,
        contains_ai_visual=payload.contains_ai_visual,
    )
    db.commit()
    if not created:
        response.status_code = 200
    return to_video_out(db, video)
