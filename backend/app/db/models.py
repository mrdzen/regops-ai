"""Database tables of the API (SPEC-005 phase 3).

- `Investigation` is one run of a catalog case: its public inputs, who started it (`visitor_id`), the execution status
  (`queued` -> `running` -> `completed` / `failed` / `cancelled`), and once completed the agent report as written to
  its file (JSON with money as decimal strings) plus the result status copied from it. The id is also the agent's
  `run_id` and its checkpoint thread id. A technical failure sets `failed` and `error`, never a result status.
- `RunEvent` is one finished graph node of a run, numbered by `seq` within the run; the primary key
  (`investigation_id`, `seq`) makes a repeated write of the same event impossible.
- Nothing here computes a status or a number: the pipeline and the agent do, and their output is stored unchanged.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal, get_args

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ExecutionStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
EXECUTION_STATUSES: tuple[str, ...] = get_args(ExecutionStatus)
FINISHED = frozenset({"completed", "failed", "cancelled"})


class Base(DeclarativeBase):
    pass


class Investigation(Base):
    __tablename__ = "investigations"
    __table_args__ = (
        UniqueConstraint("visitor_id", "idempotency_key", name="uq_investigations_visitor_idempotency_key"),
        Index("ix_investigations_visitor_created", "visitor_id", "created_at"),
        CheckConstraint(
            f"execution_status IN ({', '.join(repr(x) for x in EXECUTION_STATUSES)})",
            name="ck_investigations_execution_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    visitor_id: Mapped[str | None] = mapped_column(String(64))
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    case_id: Mapped[str] = mapped_column(String(64))
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    is_replay: Mapped[bool] = mapped_column(default=False, server_default=false())
    execution_status: Mapped[ExecutionStatus] = mapped_column(String(16), default="queued", server_default="queued")
    cancel_requested: Mapped[bool] = mapped_column(default=False, server_default=false())
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result_status: Mapped[str | None] = mapped_column(String(32))
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    model_label: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def is_finished(self) -> bool:
        return self.execution_status in FINISHED

    def finish(self, status: ExecutionStatus, *, error: str | None = None) -> None:
        """The one transition to a final execution status (the caller commits)."""
        assert status in FINISHED, status
        self.execution_status = status
        self.error = error
        self.finished_at = datetime.now(UTC)

    events: Mapped[list[RunEvent]] = relationship(
        back_populates="investigation", order_by="RunEvent.seq", cascade="all, delete-orphan", passive_deletes=True
    )


class RunEvent(Base):
    __tablename__ = "run_events"

    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), primary_key=True
    )
    seq: Mapped[int] = mapped_column(primary_key=True)
    node: Mapped[str] = mapped_column(String(32))
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB)
    counters: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())

    investigation: Mapped[Investigation] = relationship(back_populates="events")
