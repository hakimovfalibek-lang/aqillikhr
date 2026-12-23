"""Detektor YOLOv8n (AGPL) dan YOLOX-Tiny (Apache-2.0) ga almashdi: standart ishonch chegarasi 0,50 → 0,70

Ballar taqsimoti boshqa: YOLOX da 0,70 YOLOv8n dagi 0,50 bilan bir xil soxta signal beradi (bot/modellar/README.md).
Faqat standart qiymatda turgan kameralar o'zgaradi. Qo'lda sozlangan chegaraga tegilmaydi.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("cameras", "min_confidence", server_default=sa.text("0.70"), existing_type=sa.Numeric(3, 2), existing_nullable=False)
    op.execute("UPDATE cameras SET min_confidence = 0.70 WHERE min_confidence = 0.50")


def downgrade() -> None:
    op.execute("UPDATE cameras SET min_confidence = 0.50 WHERE min_confidence = 0.70")
    op.alter_column("cameras", "min_confidence", server_default=sa.text("0.50"), existing_type=sa.Numeric(3, 2), existing_nullable=False)
