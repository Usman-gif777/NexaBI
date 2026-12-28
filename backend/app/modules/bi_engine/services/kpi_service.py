import uuid
from datetime import UTC, datetime

from pydantic import TypeAdapter

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.bi import KPIDefinition
from app.models.worksheet import Worksheet
from app.modules.bi_engine.calculators.kpi import calculate_kpi
from app.modules.bi_engine.exceptions import CalculationError
from app.modules.bi_engine.schemas.entities import KPIList, KPIRead
from app.modules.bi_engine.schemas.requests import KPIBody, KPIConfig, KPIPreviewRequest
from app.modules.bi_engine.schemas.results import KPIResult
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.services.kpi_templates import TEMPLATES
from app.modules.bi_engine.validators.definitions import validate_kpi

_CONFIG = TypeAdapter(KPIConfig)


class InvalidKPIError(AppError):
    status_code = 422
    code = "invalid_kpi"


class KPIService:
    def __init__(self, ctx: BIContext) -> None:
        self.ctx = ctx

    def templates(self):
        return TEMPLATES

    def _issues(self, ws: Worksheet, config) -> list[str]:
        try:
            validate_kpi(self.ctx.loader.schema_only(ws), config)
        except (CalculationError, AppError) as exc:
            return [exc.message]
        return []

    def _read(self, ws: Worksheet, k: KPIDefinition) -> KPIRead:
        config = _CONFIG.validate_python(k.configuration)
        return KPIRead(
            id=k.id, worksheet_id=k.worksheet_id, name=k.name, description=k.description,
            calculation_type=k.calculation_type, configuration=config, format_type=k.format_type,  # type: ignore[arg-type]
            issues=self._issues(ws, config), created_at=k.created_at, updated_at=k.updated_at)

    def list_page(self, ws: Worksheet, page: int, page_size: int) -> KPIList:
        total = self.ctx.bi.count_kpis(ws.id)
        items = self.ctx.bi.list_kpis(ws.id, offset=(page - 1) * page_size, limit=page_size)
        return KPIList(items=[self._read(ws, k) for k in items], total=total, page=page, page_size=page_size)

    def _get(self, kpi_id: uuid.UUID) -> tuple[Worksheet, KPIDefinition]:
        k = self.ctx.bi.get_kpi(kpi_id)
        if k is None:
            raise NotFoundError(f"KPI {kpi_id} was not found.")
        return self.ctx.worksheet(k.worksheet_id), k

    def read(self, kpi_id: uuid.UUID) -> KPIRead:
        ws, k = self._get(kpi_id)
        return self._read(ws, k)

    def _check_name(self, ws: Worksheet, name: str, exclude: uuid.UUID | None) -> None:
        key = name.casefold()
        if any(o.name.casefold() == key and o.id != exclude for o in self.ctx.bi.list_kpis(ws.id)):
            raise ConflictError(f"A KPI named '{name}' already exists in this worksheet.")

    def _validate(self, ws: Worksheet, config) -> None:
        issues = self._issues(ws, config)
        if issues:
            raise InvalidKPIError(" ".join(issues))

    def create(self, ws: Worksheet, body: KPIBody) -> KPIRead:
        self._check_name(ws, body.name, None)
        self._validate(ws, body.configuration)
        k = KPIDefinition(
            worksheet_id=ws.id, name=body.name, description=body.description,
            calculation_type=body.configuration.type, configuration=body.configuration.model_dump(mode="json"),
            format_type=body.format_type)
        self.ctx.bi.add(k)
        self.ctx.bi.commit()
        return self._read(ws, k)

    def update(self, kpi_id: uuid.UUID, body: KPIBody) -> KPIRead:
        ws, k = self._get(kpi_id)
        self._check_name(ws, body.name, k.id)
        self._validate(ws, body.configuration)
        k.name, k.description, k.format_type = body.name, body.description, body.format_type
        k.calculation_type = body.configuration.type
        k.configuration = body.configuration.model_dump(mode="json")
        k.updated_at = datetime.now(UTC)
        self.ctx.bi.commit()
        return self._read(ws, k)

    def delete(self, kpi_id: uuid.UUID) -> None:
        _, k = self._get(kpi_id)
        self.ctx.bi.delete(k)
        self.ctx.bi.commit()

    def calculate(self, kpi_id: uuid.UUID) -> KPIResult:
        ws, k = self._get(kpi_id)
        config = _CONFIG.validate_python(k.configuration)
        return calculate_kpi(self.ctx.loader.load(ws), k.name, k.format_type, config)

    def preview(self, ws: Worksheet, body: KPIPreviewRequest) -> KPIResult:
        self._validate(ws, body.configuration)
        return calculate_kpi(self.ctx.loader.load(ws), None, body.format_type, body.configuration)
