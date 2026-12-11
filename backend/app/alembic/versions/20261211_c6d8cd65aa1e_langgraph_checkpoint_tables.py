"""langgraph checkpoint tables

The LangGraph checkpointer versions its own schema (`PostgresSaver.MIGRATIONS`, applied by `setup()` and recorded in
`checkpoint_migrations`). This revision runs that `setup()`, so `alembic upgrade head` is the one step that prepares
the database; the tables stay out of autogenerate and `alembic check` (`include_name` in `env.py`).

When an upgrade of `langgraph-checkpoint-postgres` adds a step to `MIGRATIONS`, add a new revision that calls
`setup()` again (`setup()` applies only the missing steps); `tests/test_db.py` fails until then.

Downgrading drops the tables and every stored checkpoint with them.

Revision ID: c6d8cd65aa1e
Revises: b72afcbc22a9
Create Date: 2026-12-11 12:00:00.000000
"""

from collections.abc import Sequence

import psycopg
from alembic import op
from langgraph.checkpoint.postgres import PostgresSaver

revision: str = "c6d8cd65aa1e"
down_revision: str | None = "b72afcbc22a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("checkpoint_writes", "checkpoint_blobs", "checkpoints", "checkpoint_migrations")


def upgrade() -> None:
    # Some steps are `CREATE INDEX CONCURRENTLY`, which cannot run inside a transaction.
    with op.get_context().autocommit_block():
        conn = op.get_bind().connection.driver_connection
        if not isinstance(conn, psycopg.Connection):
            raise TypeError(f"the checkpoint tables need a psycopg connection, not {type(conn).__name__}")
        PostgresSaver(conn).setup()


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")
