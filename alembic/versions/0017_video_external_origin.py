"""video external origin (EXT-1)

Adds `videos.origin` (enum string, NOT NULL) plus `videos.external_source`
and `videos.external_asset_sha256` (both nullable, the latter unique).

Before this migration a Video could only come from a Script or a Clip —
"exactly one of the two", enforced in the service layer. EXT-1 adds a third
case where neither FK is set: an asset rendered outside this system and
registered by public URL. `origin` is stored explicitly rather than derived
from which FK is NULL so that a bug nulling both cannot silently present as
a legitimately external (and therefore publishable) row.

BACKFILL CASING — this is migration 0016's lesson applied, not repeated:
0016 was a real production outage (`LookupError: 'upload' is not among the
defined enum values`) caused by 0014 backfilling via
`server_default='upload'` — the enum's *value* — while SQLAlchemy's
`Enum(native_enum=False)` reads and writes the member *name*. So there is
deliberately no `server_default` here, and the two UPDATEs below write
'SCRIPT'/'CLIP' (names), not 'script'/'clip' (values). The column is added
nullable, backfilled, and only then made NOT NULL.

Every pre-EXT-1 row has exactly one of the two FKs set, so
`clip_id IS NOT NULL` and `clip_id IS NULL` partition the table exactly;
no row is left NULL for the NOT NULL step to reject.

The unique constraint on `external_asset_sha256` permits any number of NULLs
(every non-external row), which is what is wanted — only real digests are
required to be unique. Same reasoning as 0014's
uq_source_videos_source_external_id.

Revision ID: 0017
Revises: 0016
Create Date: 2026-08-28 10:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0017'
down_revision: Union[str, Sequence[str], None] = '0016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


videos = sa.table(
    'videos',
    sa.column('origin', sa.String),
    sa.column('clip_id', sa.Integer),
)


def upgrade() -> None:
    with op.batch_alter_table('videos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('origin', sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column('external_source', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('external_asset_sha256', sa.String(length=64), nullable=True))
        batch_op.create_unique_constraint(
            'uq_videos_external_asset_sha256', ['external_asset_sha256']
        )

    # Member NAMES, not values — see this file's docstring.
    op.execute(videos.update().where(videos.c.clip_id.isnot(None)).values(origin='CLIP'))
    op.execute(videos.update().where(videos.c.clip_id.is_(None)).values(origin='SCRIPT'))

    with op.batch_alter_table('videos', schema=None) as batch_op:
        batch_op.alter_column('origin', existing_type=sa.String(length=32), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table('videos', schema=None) as batch_op:
        batch_op.drop_constraint('uq_videos_external_asset_sha256', type_='unique')
        batch_op.drop_column('external_asset_sha256')
        batch_op.drop_column('external_source')
        batch_op.drop_column('origin')
