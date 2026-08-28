from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from content_factory.db.base import Base
from content_factory.db.models.enums import ProcessingStatus, VideoOrigin, VideoStatus
from content_factory.db.models.mixins import TimestampMixin


class Video(TimestampMixin, Base):
    """A rendered video, from one of three origins (see `origin`): the
    template-based production pipeline (ARCHITECTURE.md §2.3, adjustment
    #2), the clip factory, or an asset rendered outside this system and
    registered by public URL (EXT-1).

    `status` tracks the whole content-item lifecycle relevant to Phase 1
    (draft -> pending_render -> rendered -> pending_review -> approved /
    rejected / revision_requested -> published), matching the state machine
    in ARCHITECTURE.md §1.2. `render_status` is the narrower, technical
    status of just the render step, kept separate because a render can fail
    and be retried without the whole content item needing a new row — and
    because it, combined with render_requested_at/render_completed_at, is
    exactly the queue-friendly shape adjustment #7 asked for.
    """

    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Nullable as of the clip-factory addition: a Video now originates from
    # either a Script (AI-written-from-scratch pipeline, script_id set) or a
    # Clip (real-footage montage pipeline, clip_id set) — exactly one of the
    # two, enforced in services/clip_service.py and production_service.py
    # respectively rather than as a DB constraint, matching this codebase's
    # existing style of enforcing invariants in the service layer.
    script_id: Mapped[int | None] = mapped_column(ForeignKey("scripts.id"), nullable=True, index=True)
    clip_id: Mapped[int | None] = mapped_column(ForeignKey("clips.id"), nullable=True, index=True)

    # EXT-1: which pipeline produced this row. Deliberately has no default —
    # both in-tree construction sites (services/clip_service.py,
    # api/routers/content.py) pass it explicitly, and a new site that forgets
    # hits a NOT NULL violation at flush instead of silently inheriting
    # somebody else's origin.
    #
    # Not indexed, per this file's own standard: `status` is indexed because
    # it is filtered in a live query path (PHASE1_AUDIT.md F6); nothing
    # filters on origin today, so an index here would be forward-looking.
    origin: Mapped[VideoOrigin] = mapped_column(
        Enum(VideoOrigin, native_enum=False, length=32), nullable=False
    )

    # EXTERNAL rows only. `external_asset_sha256` is the digest of the asset
    # bytes themselves, and is what makes registration idempotent: re-running
    # the producing workflow over the same source yields the same digest, so
    # the replay returns the existing row instead of creating a second Video
    # that could be published as a duplicate. Unique rather than merely
    # indexed — allowing two rows for one asset is the failure this prevents.
    # NULL for every non-external row, and both SQLite and Postgres permit
    # any number of NULLs under a unique constraint (same reasoning as
    # migration 0014's uq_source_videos_source_external_id).
    external_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_asset_sha256: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True
    )

    # v1.1 (PHASE1_AUDIT.md F6): indexed — filtered directly in
    # list_pending_review's WHERE clause and grouped by in the dashboard
    # summary; this was a real missing index on a live query path, not a
    # forward-looking one.
    status: Mapped[VideoStatus] = mapped_column(
        Enum(VideoStatus, native_enum=False, length=32), default=VideoStatus.DRAFT, index=True
    )

    template_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    render_status: Mapped[ProcessingStatus] = mapped_column(
        Enum(ProcessingStatus, native_enum=False, length=32),
        default=ProcessingStatus.PENDING,
    )
    render_requested_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    render_completed_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    asset_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)

    voice_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    caption_style: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contains_ai_voice: Mapped[bool] = mapped_column(Boolean, default=True)
    contains_ai_visual: Mapped[bool] = mapped_column(Boolean, default=False)

    qc_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    qc_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    tts_agent_run_id: Mapped[int | None] = mapped_column(ForeignKey("agent_runs.id"), nullable=True)
    render_agent_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("agent_runs.id"), nullable=True
    )

    script: Mapped["Script | None"] = relationship(back_populates="videos")  # noqa: F821
    clip: Mapped["Clip | None"] = relationship(back_populates="video")  # noqa: F821

    def __repr__(self) -> str:  # pragma: no cover
        return f"Video(id={self.id}, status={self.status})"
