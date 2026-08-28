"""EXT-1: the pre-existing pipelines must keep stamping a real origin.

`videos.origin` is NOT NULL with no default, deliberately — a construction
site that forgets it should fail at flush rather than inherit somebody
else's origin. These pin that both in-tree sites still set it, so the
"nullable both FKs" case stays exclusively external.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from content_factory.db.models.enums import VideoOrigin, VideoStatus
from content_factory.db.models.video import Video


def test_origin_has_no_default_so_a_forgetful_call_site_fails_loudly(db_session):
    db_session.add(Video(status=VideoStatus.DRAFT))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_external_asset_digest_is_unique(db_session):
    sha = "c" * 64
    db_session.add(
        Video(origin=VideoOrigin.EXTERNAL, status=VideoStatus.RENDERED, external_asset_sha256=sha)
    )
    db_session.flush()
    db_session.add(
        Video(origin=VideoOrigin.EXTERNAL, status=VideoStatus.RENDERED, external_asset_sha256=sha)
    )
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_many_non_external_rows_may_share_a_null_digest(db_session):
    for _ in range(3):
        db_session.add(Video(origin=VideoOrigin.SCRIPT, status=VideoStatus.DRAFT))
    db_session.flush()  # must not raise
