"""indexes for search, filters, sorting and duplicate detection"""
from alembic import op

revision = "0002"
down_revision = "0001"

LIVE = "where deleted_at is null"
INDEXES = {
    # Keyword search, including misspellings (trigram similarity).
    "ix_person_search_trgm": f"persons using gin (search_text gin_trgm_ops) {LIVE}",
    "ix_person_phone_trgm": f"persons using gin (phone gin_trgm_ops) {LIVE}",
    # Default order, for the whole district and within one organisation or department.
    "ix_person_name": f"persons (full_name, id) {LIVE}",
    "ix_person_org_name": f"persons (organization_id, full_name, id) {LIVE}",
    "ix_person_dept_name": f"persons (department_id, full_name, id) {LIVE}",
    # Filters.
    "ix_person_updated": f"persons (updated_at, id) {LIVE}",
    "ix_person_type_city": f"persons (person_type, city) {LIVE}",
    "ix_person_city": f"persons (city) {LIVE}",
    "ix_person_class_year": f"persons ((attributes->>'class_year')) {LIVE}",
    "ix_activity_kind_date": "activities (kind, event_date, person_id)",
    "ix_activity_date": "activities (event_date, person_id)",
    # Candidate groups for duplicate detection.
    "ix_person_phone": f"persons (phone) {LIVE}",
    "ix_person_birth": f"persons (date_of_birth) {LIVE}",
    "ix_person_email": f"persons (lower(email)) {LIVE}",
}


def upgrade() -> None:
    for name, definition in INDEXES.items():
        op.execute(f"create index {name} on {definition}")


def downgrade() -> None:
    for name in INDEXES:
        op.execute(f"drop index {name}")
