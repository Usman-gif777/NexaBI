import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.bi import FieldRoleOverride, KPIDefinition, MeasureDefinition


class BIRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # measures
    def list_measures(self, worksheet_id: uuid.UUID, *, offset: int = 0, limit: int | None = None,
                      active_only: bool = False) -> Sequence[MeasureDefinition]:
        stmt = select(MeasureDefinition).where(MeasureDefinition.worksheet_id == worksheet_id)
        if active_only:
            stmt = stmt.where(MeasureDefinition.is_active.is_(True))
        stmt = stmt.order_by(func.lower(MeasureDefinition.name)).offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return self.db.scalars(stmt).all()

    def count_measures(self, worksheet_id: uuid.UUID) -> int:
        return self.db.scalar(select(func.count()).select_from(MeasureDefinition)
                              .where(MeasureDefinition.worksheet_id == worksheet_id)) or 0

    def get_measure(self, measure_id: uuid.UUID) -> MeasureDefinition | None:
        return self.db.get(MeasureDefinition, measure_id)

    # KPIs
    def list_kpis(self, worksheet_id: uuid.UUID, *, offset: int = 0, limit: int | None = None) -> Sequence[KPIDefinition]:
        stmt = (select(KPIDefinition).where(KPIDefinition.worksheet_id == worksheet_id)
                .order_by(func.lower(KPIDefinition.name)).offset(offset))
        if limit is not None:
            stmt = stmt.limit(limit)
        return self.db.scalars(stmt).all()

    def count_kpis(self, worksheet_id: uuid.UUID) -> int:
        return self.db.scalar(select(func.count()).select_from(KPIDefinition)
                              .where(KPIDefinition.worksheet_id == worksheet_id)) or 0

    def get_kpi(self, kpi_id: uuid.UUID) -> KPIDefinition | None:
        return self.db.get(KPIDefinition, kpi_id)

    # roles
    def roles_for(self, column_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not column_ids:
            return {}
        rows = self.db.scalars(select(FieldRoleOverride).where(FieldRoleOverride.column_id.in_(column_ids))).all()
        return {r.column_id: r.role for r in rows}

    def get_role(self, column_id: uuid.UUID) -> FieldRoleOverride | None:
        return self.db.scalars(select(FieldRoleOverride).where(FieldRoleOverride.column_id == column_id)).first()

    def add(self, obj: object) -> None:
        self.db.add(obj)

    def delete(self, obj: object) -> None:
        self.db.delete(obj)

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
