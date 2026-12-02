"""Optional reviewer corrective evidence, kept private and scoped to a dispute."""
from alembic import op
import sqlalchemy as sa
revision='0002_corrective_evidence'
down_revision='0001'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('disputes',sa.Column('corrective_note',sa.Text(),nullable=True))
    op.add_column('disputes',sa.Column('evidence_key',sa.String(200),nullable=True))
    op.add_column('disputes',sa.Column('evidence_hash',sa.String(64),nullable=True))

def downgrade():
    with op.batch_alter_table('disputes') as batch:
        batch.drop_column('evidence_hash')
        batch.drop_column('evidence_key')
        batch.drop_column('corrective_note')
