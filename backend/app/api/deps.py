import uuid
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.ai.base import AIProvider
from app.ai.registry import build_provider
from app.ai.services.ai_service import AIService
from app.ai.services.analytics_service import AnalyticsService
from app.ai.services.conversation_service import ConversationService
from app.ai.services.dashboard_ai_service import DashboardAIService
from app.ai.services.edit_service import DashboardEditService
from app.ai.services.usage_service import UsageService
from app.ai.workbook_context import WorkbookContextBuilder
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.exports.data import ExportDataBuilder
from app.exports.service import ExportService
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.services.dataset_loader import DatasetLoader
from app.modules.bi_engine.services.kpi_service import KPIService
from app.modules.dashboard_engine.services.builder_service import (
    DashboardBuilderService,
)
from app.modules.dashboard_engine.services.dashboard_service import DashboardService
from app.modules.dashboard_engine.services.filter_options_service import (
    FilterOptionsService,
)
from app.modules.dashboard_engine.services.generation_service import (
    GenerationService,
    RecommendationService,
)
from app.modules.dashboard_engine.services.results_service import (
    DashboardResultsService,
)
from app.modules.dashboard_engine.templates.service import TemplateService
from app.modules.dashboard_engine.validators.widget_validator import WidgetValidator
from app.repositories.access_repository import AccessRepository
from app.repositories.ai_conversation_repository import AIConversationRepository
from app.repositories.ai_usage_repository import AIUsageRepository
from app.repositories.bi_repository import BIRepository
from app.repositories.dashboard_repository import DashboardRepository
from app.repositories.data_source_repository import DataSourceRepository
from app.repositories.export_repository import ExportRepository
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.sharing_repository import SharingRepository
from app.repositories.user_repository import UserRepository
from app.repositories.worksheet_repository import WorksheetRepository
from app.services.data_source_service import DataSourceService
from app.services.project_service import ProjectService
from app.services.public_service import PublicService
from app.services.sharing_service import SharingService
from app.services.worksheet_service import WorksheetService
from app.storage.base import StorageService
from app.storage.deps import get_storage

DbSession = Annotated[Session, Depends(get_db)]
Storage = Annotated[StorageService, Depends(get_storage)]


def get_project_service(db: DbSession, storage: Storage) -> ProjectService:
    return ProjectService(ProjectRepository(db), storage)


def get_data_source_service(db: DbSession, storage: Storage) -> DataSourceService:
    return DataSourceService(DataSourceRepository(db), ProjectRepository(db), storage)


ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]
DataSourceServiceDep = Annotated[DataSourceService, Depends(get_data_source_service)]


def get_worksheet_service(db: DbSession, storage: Storage) -> WorksheetService:
    return WorksheetService(DataSourceRepository(db), WorksheetRepository(db), storage)


WorksheetServiceDep = Annotated[WorksheetService, Depends(get_worksheet_service)]


def get_bi_context(db: DbSession, storage: Storage) -> BIContext:
    bi = BIRepository(db)
    return BIContext(WorksheetRepository(db), bi, DatasetLoader(storage, bi))


BIContextDep = Annotated[BIContext, Depends(get_bi_context)]


def get_dashboard_service(db: DbSession, storage: Storage) -> DashboardService:
    ctx = get_bi_context(db, storage)
    return DashboardService(DashboardRepository(db), ProjectRepository(db), WidgetValidator(ctx))


def get_recommendation_service(db: DbSession, storage: Storage) -> RecommendationService:
    return RecommendationService(get_bi_context(db, storage))


def get_generation_service(db: DbSession, storage: Storage) -> GenerationService:
    return GenerationService(get_bi_context(db, storage), get_dashboard_service(db, storage), DashboardRepository(db))


def get_results_service(db: DbSession, storage: Storage) -> DashboardResultsService:
    return DashboardResultsService(
        get_bi_context(db, storage), get_dashboard_service(db, storage), DashboardRepository(db),
        get_worksheet_service(db, storage),
    )


def get_builder_service(db: DbSession, storage: Storage) -> DashboardBuilderService:
    ds = get_dashboard_service(db, storage)
    return DashboardBuilderService(DashboardRepository(db), ds, ds.validator)


def get_filter_options_service(db: DbSession, storage: Storage) -> FilterOptionsService:
    return FilterOptionsService(get_bi_context(db, storage))


DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]
RecommendationServiceDep = Annotated[RecommendationService, Depends(get_recommendation_service)]
GenerationServiceDep = Annotated[GenerationService, Depends(get_generation_service)]
ResultsServiceDep = Annotated[DashboardResultsService, Depends(get_results_service)]


def get_export_service(db: DbSession, storage: Storage, settings: Annotated[Settings, Depends(get_settings)]) -> ExportService:
    builder = ExportDataBuilder(get_dashboard_service(db, storage), get_results_service(db, storage))
    return ExportService(ExportRepository(db), storage, builder, settings)


ExportServiceDep = Annotated[ExportService, Depends(get_export_service)]
BuilderServiceDep = Annotated[DashboardBuilderService, Depends(get_builder_service)]


def get_sharing_service(db: DbSession) -> SharingService:
    return SharingService(SharingRepository(db), UserRepository(db), AccessRepository(db), OrganizationRepository(db))


def get_public_service(db: DbSession, storage: Storage, settings: Annotated[Settings, Depends(get_settings)]) -> PublicService:
    sharing = get_sharing_service(db)
    return PublicService(
        SharingRepository(db), sharing, get_dashboard_service(db, storage), get_results_service(db, storage),
        get_filter_options_service(db, storage), DashboardRepository(db), settings,
    )


SharingServiceDep = Annotated[SharingService, Depends(get_sharing_service)]
PublicServiceDep = Annotated[PublicService, Depends(get_public_service)]
FilterOptionsServiceDep = Annotated[FilterOptionsService, Depends(get_filter_options_service)]


def get_ai_provider(settings: Annotated[Settings, Depends(get_settings)]) -> AIProvider | None:
    """Overridable in tests (``app.dependency_overrides``) so no test ever reaches the network."""
    return build_provider(settings)


def get_ai_service(
    request: Request,
    db: DbSession,
    provider: Annotated[AIProvider | None, Depends(get_ai_provider)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AIService:
    """Usage rows are stamped with the signed-in user (set by the route guard). Ordinary users can read back only their
    own rows; if no user is known the view is empty rather than global."""
    user = getattr(request.state, "user", None)
    view = None if (user is not None and user.is_admin) else (user.id if user is not None else uuid.uuid4())
    usage = UsageService(
        AIUsageRepository(db), settings, actor_id=user.id if user is not None else None, view_user_id=view
    )
    return AIService(provider, usage, settings)


AIServiceDep = Annotated[AIService, Depends(get_ai_service)]


def get_conversation_service(db: DbSession, settings: Annotated[Settings, Depends(get_settings)]) -> ConversationService:
    return ConversationService(AIConversationRepository(db), ProjectRepository(db), settings)


def get_dashboard_ai_service(
    db: DbSession,
    storage: Storage,
    ai: AIServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DashboardAIService:
    ctx = get_bi_context(db, storage)
    return DashboardAIService(
        ctx, ai, WorkbookContextBuilder(ctx, ProjectRepository(db), DataSourceRepository(db), settings),
        get_conversation_service(db, settings), get_dashboard_service(db, storage),
        get_builder_service(db, storage), get_results_service(db, storage),
    )


def get_analytics_service(
    db: DbSession,
    storage: Storage,
    ai: AIServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AnalyticsService:
    ctx = get_bi_context(db, storage)
    return AnalyticsService(
        ctx, ai, WorkbookContextBuilder(ctx, ProjectRepository(db), DataSourceRepository(db), settings),
        get_conversation_service(db, settings), get_dashboard_service(db, storage),
    )


ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]
def get_edit_service(
    db: DbSession,
    storage: Storage,
    ai: AIServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DashboardEditService:
    ctx = get_bi_context(db, storage)
    return DashboardEditService(
        ctx, ai, WorkbookContextBuilder(ctx, ProjectRepository(db), DataSourceRepository(db), settings),
        get_conversation_service(db, settings), get_dashboard_service(db, storage), get_results_service(db, storage),
    )


EditServiceDep = Annotated[DashboardEditService, Depends(get_edit_service)]
AnalyticsServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]
DashboardAIServiceDep = Annotated[DashboardAIService, Depends(get_dashboard_ai_service)]


def get_template_service(db: DbSession, storage: Storage) -> TemplateService:
    ctx = get_bi_context(db, storage)
    return TemplateService(ctx, KPIService(ctx), get_generation_service(db, storage))


TemplateServiceDep = Annotated[TemplateService, Depends(get_template_service)]
