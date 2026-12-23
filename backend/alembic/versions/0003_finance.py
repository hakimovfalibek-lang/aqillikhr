"""Moliyaviy tahlil (demo): bo'linmalar, daromad va xarajat yozuvlari, taqsimot, ehtimoliy xavf"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('finance_units',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=150), nullable=False),
    sa.Column('warehouse_id', sa.UUID(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(kind = 'warehouse') = (warehouse_id IS NOT NULL)", name=op.f('ck_finance_units_warehouse')),
    sa.CheckConstraint("kind IN ('workshop', 'warehouse')", name=op.f('ck_finance_units_kind')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_finance_units_org_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['warehouse_id'], ['warehouses.id'], name=op.f('fk_finance_units_warehouse_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_units')),
    sa.UniqueConstraint('warehouse_id', name=op.f('uq_finance_units_warehouse_id'))
    )
    op.create_index(op.f('ix_finance_units_org_id'), 'finance_units', ['org_id'], unique=False)
    op.create_index('uq_finance_units_workshop', 'finance_units', ['org_id', 'name'], unique=True, postgresql_where=sa.text("kind = 'workshop'"))
    op.create_table('finance_entries',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('description', sa.String(length=300), nullable=False),
    sa.Column('amount', sa.Numeric(precision=16, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), server_default='UZS', nullable=False),
    sa.Column('entry_date', sa.Date(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('origin', sa.String(length=20), nullable=False),
    sa.Column('payroll_period_id', sa.UUID(), nullable=True),
    sa.Column('event_id', sa.UUID(), nullable=True),
    sa.Column('document_id', sa.UUID(), nullable=True),
    sa.Column('basis', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('decided_by', sa.UUID(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decision_note', sa.String(length=500), nullable=True),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.CheckConstraint("(kind = 'income' AND category IN ('product_sales', 'production', 'service', 'other_income')) OR (kind = 'expense' AND category IN ('payroll', 'raw_materials', 'utilities', 'logistics', 'maintenance', 'equipment', 'warehouse_ops', 'inventory_loss', 'other_expense'))", name=op.f('ck_finance_entries_category')),
    sa.CheckConstraint("(origin = 'incident') = (event_id IS NOT NULL)", name=op.f('ck_finance_entries_event_link')),
    sa.CheckConstraint("(origin = 'payroll') = (payroll_period_id IS NOT NULL)", name=op.f('ck_finance_entries_payroll_link')),
    sa.CheckConstraint("kind IN ('income', 'expense')", name=op.f('ck_finance_entries_kind')),
    sa.CheckConstraint("origin IN ('manual', 'seed', 'payroll', 'incident')", name=op.f('ck_finance_entries_origin')),
    sa.CheckConstraint("status IN ('draft', 'pending', 'approved', 'rejected', 'reversed')", name=op.f('ck_finance_entries_status')),
    sa.CheckConstraint('amount > 0', name=op.f('ck_finance_entries_amount')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_finance_entries_created_by'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['decided_by'], ['users.id'], name=op.f('fk_finance_entries_decided_by'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['document_id'], ['inventory_documents.id'], name=op.f('fk_finance_entries_document_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_finance_entries_event_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_finance_entries_org_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['payroll_period_id'], ['payroll_periods.id'], name=op.f('fk_finance_entries_payroll_period_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_entries')),
    sa.UniqueConstraint('org_id', 'number', name=op.f('uq_finance_entries_org_id_number'))
    )
    op.create_index(op.f('ix_finance_entries_event_id'), 'finance_entries', ['event_id'], unique=False)
    op.create_index('ix_finance_entries_org_date', 'finance_entries', ['org_id', 'entry_date'], unique=False)
    op.create_index(op.f('ix_finance_entries_org_id'), 'finance_entries', ['org_id'], unique=False)
    op.create_index('uq_finance_entries_event', 'finance_entries', ['event_id'], unique=True, postgresql_where=sa.text("event_id IS NOT NULL AND status IN ('pending', 'approved')"))
    op.create_index('uq_finance_entries_payroll', 'finance_entries', ['payroll_period_id'], unique=True, postgresql_where=sa.text('payroll_period_id IS NOT NULL'))
    op.create_table('loss_exposures',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('event_id', sa.UUID(), nullable=False),
    sa.Column('document_id', sa.UUID(), nullable=True),
    sa.Column('product', sa.String(length=200), nullable=True),
    sa.Column('quantity', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('unit_value', sa.Numeric(precision=16, scale=2), nullable=False),
    sa.Column('amount', sa.Numeric(precision=16, scale=2), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("source IN ('document', 'manual')", name=op.f('ck_loss_exposures_source')),
    sa.CheckConstraint('quantity > 0 AND unit_value > 0 AND amount > 0', name=op.f('ck_loss_exposures_amount')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_loss_exposures_created_by'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['document_id'], ['inventory_documents.id'], name=op.f('fk_loss_exposures_document_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_loss_exposures_event_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_loss_exposures_org_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_loss_exposures')),
    sa.UniqueConstraint('event_id', name=op.f('uq_loss_exposures_event_id'))
    )
    op.create_index(op.f('ix_loss_exposures_org_id'), 'loss_exposures', ['org_id'], unique=False)
    op.create_table('finance_lines',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('entry_id', sa.UUID(), nullable=False),
    sa.Column('unit_id', sa.UUID(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=16, scale=2), nullable=False),
    sa.CheckConstraint('amount > 0', name=op.f('ck_finance_lines_amount')),
    sa.ForeignKeyConstraint(['entry_id'], ['finance_entries.id'], name=op.f('fk_finance_lines_entry_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_finance_lines_org_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['unit_id'], ['finance_units.id'], name=op.f('fk_finance_lines_unit_id'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finance_lines'))
    )
    op.create_index(op.f('ix_finance_lines_entry_id'), 'finance_lines', ['entry_id'], unique=False)
    op.create_index(op.f('ix_finance_lines_org_id'), 'finance_lines', ['org_id'], unique=False)
    op.create_index(op.f('ix_finance_lines_unit_id'), 'finance_lines', ['unit_id'], unique=False)
    op.add_column('document_lines', sa.Column('unit_value', sa.Numeric(precision=16, scale=2), nullable=True))
    op.add_column('employees', sa.Column('finance_unit_id', sa.UUID(), nullable=True))
    op.create_index(op.f('ix_employees_finance_unit_id'), 'employees', ['finance_unit_id'], unique=False)
    op.create_foreign_key(op.f('fk_employees_finance_unit_id'), 'employees', 'finance_units', ['finance_unit_id'], ['id'], ondelete='SET NULL')
    # Mavjud omborlar uchun hisobot birligi va xodimlarning boshlang'ich biriktirilishi (o'z ombori)
    op.execute("INSERT INTO finance_units (id, org_id, kind, name, warehouse_id, is_active) SELECT gen_random_uuid(), org_id, 'warehouse', name, id, is_active FROM warehouses")
    op.execute("UPDATE employees e SET finance_unit_id = u.id FROM finance_units u WHERE u.warehouse_id = e.warehouse_id")
    op.add_column('organizations', sa.Column('finance_counter', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('organizations', 'finance_counter')
    op.drop_constraint(op.f('fk_employees_finance_unit_id'), 'employees', type_='foreignkey')
    op.drop_index(op.f('ix_employees_finance_unit_id'), table_name='employees')
    op.drop_column('employees', 'finance_unit_id')
    op.drop_column('document_lines', 'unit_value')
    op.drop_index(op.f('ix_finance_lines_unit_id'), table_name='finance_lines')
    op.drop_index(op.f('ix_finance_lines_org_id'), table_name='finance_lines')
    op.drop_index(op.f('ix_finance_lines_entry_id'), table_name='finance_lines')
    op.drop_table('finance_lines')
    op.drop_index(op.f('ix_loss_exposures_org_id'), table_name='loss_exposures')
    op.drop_table('loss_exposures')
    op.drop_index('uq_finance_entries_payroll', table_name='finance_entries', postgresql_where=sa.text('payroll_period_id IS NOT NULL'))
    op.drop_index('uq_finance_entries_event', table_name='finance_entries', postgresql_where=sa.text("event_id IS NOT NULL AND status IN ('pending', 'approved')"))
    op.drop_index(op.f('ix_finance_entries_org_id'), table_name='finance_entries')
    op.drop_index('ix_finance_entries_org_date', table_name='finance_entries')
    op.drop_index(op.f('ix_finance_entries_event_id'), table_name='finance_entries')
    op.drop_table('finance_entries')
    op.drop_index('uq_finance_units_workshop', table_name='finance_units')
    op.drop_index(op.f('ix_finance_units_org_id'), table_name='finance_units')
    op.drop_table('finance_units')
